"""Current coverage authorizes candidate documents once and preserves every processing unit."""

import hashlib
from datetime import UTC, datetime

from psycopg.rows import dict_row

from fyralis.connectors import normalize_document
from fyralis.foundation import SourceInstanceId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from tests.retrieval.conftest import commit_evidence, principal
from tests.retrieval.test_document_retrieval import _prior_sections, _section_blocks
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence
from tests.workflows.test_workflow_coverage import _store


def test_current_coverage_matches_document_function_and_bounds_candidate_work(
    connection_factory,
    tenant,
    instant,
):
    ledger = _ledger(connection_factory, tenant)
    public = _occurrence(
        tenant,
        _entitlement("reader"),
        document_key="public",
        blocks=_section_blocks(("One", "Public first section."), ("Two", "Public second section.")),
    )
    first = ledger.append_document_revision(normalize_document(public), "public")
    cutoff = first.inserted_evidence[0].evidence_sequence
    private = _occurrence(
        tenant,
        _entitlement("other"),
        document_key="private",
        blocks=_section_blocks(
            ("One", "Private first section."), ("Two", "Private second section.")
        ),
    )
    grouped = _occurrence(
        tenant,
        _entitlement().model_copy(update={"allowed_group_ids": ("team",)}),
        document_key="group",
        blocks=_section_blocks(("Group", "Group guidance.")),
    )
    unrelated = _occurrence(
        tenant,
        _entitlement("reader"),
        document_key="unrelated",
        blocks=_section_blocks(("Other", "Unrelated guidance.")),
    )
    for occurrence in (private, grouped, unrelated):
        ledger.append_document_revision(normalize_document(occurrence), occurrence.document_key)

    def admit_document_routes():
        for event in ledger.claim_document_outbox(
            tenant, "coverage-fixture", 20, datetime(2027, 1, 1, tzinfo=UTC)
        ):
            ledger.acknowledge_document_outbox(tenant, event.event_id, "coverage-fixture")

    admit_document_routes()
    ordinary = commit_evidence(
        ledger,
        tenant,
        source="coverage-ordinary",
        item="one",
        content="Ordinary input.",
    )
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
        # Exercise today's complete policy, including later source/security wrappers.
        # The oracle below invokes that policy independently for every candidate.
        assert connection.execute(
            "SELECT NOT prosecdef FROM pg_proc WHERE oid="
            "'evidence.current_document_evidence_visible(text,text,text,text[])'::regprocedure"
        ).fetchone() == (True,)

    captured = []

    class Cursor:
        def __init__(self, cursor):
            self.cursor = cursor

        def __enter__(self):
            self.cursor.__enter__()
            return self

        def __exit__(self, *args):
            return self.cursor.__exit__(*args)

        def execute(self, query, parameters):
            if "recovered_origins AS MATERIALIZED" in str(query):
                captured.append((query, parameters))
            return self.cursor.execute(query, parameters)

        def __getattr__(self, name):
            return getattr(self.cursor, name)

    class Connection:
        def __init__(self):
            self.connection = connection_factory()

        def __enter__(self):
            self.connection.__enter__()
            return self

        def __exit__(self, *args):
            return self.connection.__exit__(*args)

        def cursor(self, *args, **kwargs):
            return Cursor(self.connection.cursor(*args, **kwargs))

    coverage = _store(
        Connection,
        ledger,
        MemoryLedger(connection_factory),
        ObjectRegistry(connection_factory, ledger),
        instant,
    )
    viewer = principal(tenant).model_copy(update={"principal_id": "reader"})

    def verify(reader, through=None, *, expected_documents=None):
        for legacy in (False, True):
            result = coverage._assimilation_coverage(
                tenant,
                reader,
                include_recovered_failures=legacy,
                evidence_cutoff_sequence=through,
            )
            query, parameters = captured[-1]
            prefix = query[: query.index("visible_units AS (")]
            policy_prefix = prefix.rstrip().removesuffix(",")
            policy = (
                policy_prefix
                + """
                SELECT item.evidence_id,
                  evidence.current_document_evidence_visible(item.tenant_id,item.evidence_id,%s,%s)
                    AS expected,
                  item.evidence_id IN (SELECT evidence_id FROM visible_evidence) AS actual,
                  (SELECT count(*) FROM candidate_documents) AS candidate_documents,
                  (SELECT count(*) FROM visible_document_heads) AS checked_documents,
                  (SELECT count(*) FROM visible_document_head_keys) AS key_maps
                FROM eligible_evidence item
            """
            )
            # Preserve unchanged unit/recovery producers and digest aggregation; the
            # independent oracle uses the canonical function for every eligible input.
            oracle_prefix = query[: query.index("eligible_evidence AS MATERIALIZED")]
            oracle = (
                oracle_prefix
                + """
                visible_units AS (
                    SELECT units.* FROM units
                    JOIN evidence.items item ON item.tenant_id=%s
                      AND item.evidence_id=units.evidence_id
                    WHERE NOT (%s AND units.kind IN ('job','batch') AND units.status='failed'
                      AND EXISTS (SELECT 1 FROM recovered_origins recovered
                        WHERE recovered.event_id=units.unit_id
                          AND recovered.evidence_id=units.evidence_id))
                      AND item.access_compartments<@%s::text[]
                      AND (%s::bigint IS NULL OR item.evidence_sequence<=%s::bigint)
                      AND evidence.current_document_evidence_visible(
                          item.tenant_id,item.evidence_id,%s,%s::text[])
                )
            """
                + query[
                    query.index(
                        "                SELECT\n                    count(*) AS unit_count"
                    ) :
                ]
            )
            # Count the producer placeholders, rather than freezing the old five-
            # parameter layout before revision-route visibility was added.
            producer_count = oracle_prefix.count("%s")
            old_parameters = (
                *parameters[:producer_count],
                str(tenant),
                parameters[-1],
                sorted(reader.compartments),
                through,
                through,
                str(reader.principal_id),
                sorted(reader.compartments),
            )
            with (
                connection_factory() as connection,
                connection.cursor(row_factory=dict_row) as cursor,
            ):
                cursor.execute(
                    policy,
                    (*parameters[:-1], str(reader.principal_id), sorted(reader.compartments)),
                )
                rows = cursor.fetchall()
                assert rows or through == 0
                assert all(row["expected"] == row["actual"] for row in rows)
                if expected_documents is not None and rows:
                    assert all(row["candidate_documents"] == expected_documents for row in rows)
                assert all(
                    row["checked_documents"] <= row["candidate_documents"] and row["key_maps"] == 1
                    for row in rows
                )
                cursor.execute(query, parameters)
                actual = cursor.fetchall()
                cursor.execute(oracle, old_parameters)
                assert cursor.fetchall() == actual  # exact count and timestamp-sensitive MD5
                assert (result is None) == (actual[0]["unit_count"] == 0)
                if result is not None:
                    assert result.scope_id == "assimilation-coverage-" + actual[0]["digest"][:24]
                cursor.execute("EXPLAIN (ANALYZE,FORMAT JSON) " + query, parameters)
                plan = cursor.fetchone()["QUERY PLAN"][0]["Plan"]
                nodes = []

                def visit(node, collected=nodes):
                    collected.append(node)
                    for child in node.get("Plans", ()):
                        visit(child, collected)

                visit(plan)
                maps = [
                    node
                    for node in nodes
                    if node.get("Subplan Name") == "CTE visible_document_head_keys"
                ]
                assert len(maps) == 1 and maps[0]["Actual Loops"] <= 1
                if through == 0:
                    assert all(
                        node["Actual Loops"] == 0
                        for node in nodes
                        if node.get("Relation Name")
                        in {
                            "document_heads",
                            "document_entitlement_heads",
                            "document_entitlement_acl_entries",
                        }
                    )
        return {row["evidence_id"] for row in rows if row["actual"]}

    original_ids = verify(viewer)
    assert ordinary.evidence_id in original_ids
    assert verify(viewer, cutoff, expected_documents=2) <= original_ids
    assert verify(viewer, 0, expected_documents=0) == set()
    assert verify(viewer.model_copy(update={"principal_id": "other"})) != original_ids
    assert verify(
        viewer.model_copy(
            update={"principal_id": "group-reader", "compartments": frozenset({"team"})}
        )
    )
    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "public",
        _entitlement("other", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "withdraw-public",
    )
    withdrawn = verify(viewer)
    assert withdrawn < original_ids
    ledger.append_document_entitlement(
        tenant,
        SourceInstanceId("knowledge-docs"),
        "public",
        _entitlement("reader", observed_at=datetime(2026, 8, 14, tzinfo=UTC)),
        "restore-public",
    )
    assert verify(viewer) == original_ids
    next_public = public.model_copy(
        update={
            "revision_key": "r2",
            "predecessor_revision_key": "r1",
            "revision_order": 2,
            "raw_content_digest": hashlib.sha256(b"coverage-public-r2").hexdigest(),
            "blocks": _section_blocks(("New", "Replacement guidance.")),
        }
    )
    prior = ledger.document_manifest(tenant, SourceInstanceId("knowledge-docs"), "public", viewer)
    assert prior is not None
    ledger.append_document_revision(
        normalize_document(next_public, prior_sections=_prior_sections(prior)),
        "public-r2",
    )
    admit_document_routes()
    revised = verify(viewer)
    assert not {e.evidence_id for e in first.inserted_evidence} & revised
    prior = ledger.document_manifest(tenant, SourceInstanceId("knowledge-docs"), "public", viewer)
    assert prior is not None
    deleted = next_public.model_copy(
        update={
            "revision_key": "r3",
            "predecessor_revision_key": "r2",
            "revision_order": 3,
            "is_deleted": True,
            "blocks": (),
            "raw_content_digest": hashlib.sha256(b"coverage-public-r3-deleted").hexdigest(),
        }
    )
    ledger.append_document_revision(
        normalize_document(deleted, prior_sections=_prior_sections(prior)), "public-r3-delete"
    )
    admit_document_routes()
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT is_active FROM evidence.document_heads WHERE tenant_id=%s AND document_key='public'",
            (str(tenant),),
        ).fetchone() == (False,)
    assert verify(viewer) < revised
