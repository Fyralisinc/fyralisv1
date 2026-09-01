#!/usr/bin/env python3
"""Disposable 100k/100k indexed Retrieval functional scale proof."""

import hashlib
import json
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime

import psycopg
from psycopg import sql

from fyralis.foundation import (
    PrincipalContext,
    PrincipalId,
    RunId,
    TenantId,
)
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    PostgresRetrieval,
    RetrievalBudget,
    RetrievalSnapshot,
    SearchAnchorSet,
    SearchRequest,
)
from scripts.migrate import apply_migrations

RECORDS = 100_000


def main() -> int:
    database = f"fyralis_retrieval_scale_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect("postgresql:///postgres", autocommit=True)
    except psycopg.OperationalError as error:
        raise RuntimeError("retrieval scale proof requires local PostgreSQL") from error
    with admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    database_url = f"postgresql:///{database}"
    try:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)
            _seed(connection)

        tenant = TenantId("scale-tenant")
        principal = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId("scale-public"),
            policy_version=1,
        )

        def connect() -> psycopg.Connection[tuple[object, ...]]:
            return psycopg.connect(database_url)

        snapshot = RetrievalSnapshot(
            scope_id=RunId("retrieval-scale"),
            frozen_at=datetime.now(UTC),
            evidence_cutoff_sequence=RECORDS,
            semantic_cutoff_version=RECORDS,
            object_cutoff_version=0,
            binding_cutoff_sequence=0,
            document_catalog_version=1,
            document_entitlement_version=1,
            access_policy_version=principal.policy_version,
            access_scope_digest=_access_digest(principal),
        )
        retrieval = PostgresRetrieval(connect)
        bootstrap_started = time.perf_counter()
        bootstrap = retrieval.bootstrap(
            tenant,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=snapshot.scope_id,
                snapshot=snapshot,
                question="rarezephyrneedle",
                budget=RetrievalBudget(max_results=4, max_characters=20_000),
            ),
        )
        bootstrap_elapsed_ms = (time.perf_counter() - bootstrap_started) * 1_000
        assert {item.content for item in bootstrap.visible_evidence} == {
            "Visible rarezephyrneedle scale record."
        }
        assert {item.meaning for item in bootstrap.propositions} == {
            "Visible rarezephyrneedle scale record."
        }
        request = SearchRequest(
            questions=("rarezephyrneedle",),
            snapshot=snapshot,
            anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
            budget=RetrievalBudget(max_results=4, max_characters=20_000),
        )
        started = time.perf_counter()
        result = retrieval.search(tenant, principal, request)
        elapsed_ms = (time.perf_counter() - started) * 1_000
        assert {item.section_ordinal for item in result.results.visible_evidence} == {
            99_996,
            99_997,
            99_998,
        }
        assert any(
            item.content == "Visible rarezephyrneedle scale record."
            for item in result.results.visible_evidence
        )
        assert {item.meaning for item in result.results.propositions} == {
            "Visible rarezephyrneedle scale record."
        }
        assert result.result_count == 4
        assert result.information_needs[0].coverage.programs_attempted <= 24
        assert result.budget_consumed.consumed_characters <= 20_000
        plans = _plans(connect)
        active_document_sections = _active_document_sections(connect)
        assert active_document_sections == RECORDS
        assert "evidence_items_content_fts_idx" in plans["evidence"]
        assert "memory_propositions_meaning_fts_idx" in plans["proposition"]
        print(
            json.dumps(
                {
                    "status": "PASS",
                    "evidence_records": RECORDS,
                    "proposition_records": RECORDS,
                    "active_document_sections": active_document_sections,
                    "hidden_exact_distractors": 1,
                    "result_count": result.result_count,
                    "bootstrap_result_count": (
                        len(bootstrap.propositions) + len(bootstrap.counterevidence_candidates)
                    ),
                    "program_count": result.information_needs[0].coverage.programs_attempted,
                    "context_characters": result.budget_consumed.consumed_characters,
                    "bootstrap_context_characters": bootstrap.budget_report.consumed_characters,
                    "bootstrap_elapsed_ms": round(bootstrap_elapsed_ms, 3),
                    "elapsed_ms": round(elapsed_ms, 3),
                    "indexes": plans,
                },
                sort_keys=True,
            )
        )
        return 0
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as cleanup:
            cleanup.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database))
            )


def _seed(connection: psycopg.Connection[tuple[object, ...]]) -> None:
    connection.execute(
        """
        INSERT INTO evidence.source_descriptors (
            tenant_id, source_instance_id, descriptor_version, source_type, semantic_role,
            authority_notes, freshness_notes, revision_capability, payload_digest, registered_at
        ) VALUES (
            'scale-tenant', 'scale-source', 1, 'synthetic', 'scale fixture',
            'authoritative test data', 'fixed', 'full_snapshot_total_order', %s, now()
        )
        """,
        ("0" * 64,),
    )
    connection.execute(
        "INSERT INTO evidence.tenant_sequences VALUES ('scale-tenant', %s)",
        (RECORDS,),
    )
    connection.execute(
        """
        INSERT INTO evidence.items (
            tenant_id, evidence_id, evidence_sequence, source_instance_id,
            source_descriptor_version, source_item_key, revision_key, evidence_kind, content,
            author_locator, source_locator, access_compartments, attributes,
            stable_payload_digest, recorded_at, historical_no_semantic_route
        )
        SELECT 'scale-tenant', 'e-' || item, item, 'scale-source', 1,
               'item-' || item, 'r1', 'document',
               CASE
                   WHEN item = 99999 THEN 'Hidden rarezephyrneedle scale record.'
                   WHEN item = 99997 THEN 'Visible rarezephyrneedle scale record.'
                   ELSE 'ordinary scale record ' || item
               END,
               'scale:author', 'scale://' || item,
               CASE WHEN item = 99999 THEN ARRAY['legal']::text[] ELSE '{}'::text[] END,
               '[]'::jsonb, repeat('0', 64), now(), false
        FROM generate_series(1, %s) AS item
        """,
        (RECORDS,),
    )
    connection.execute(
        "INSERT INTO memory.tenant_versions VALUES ('scale-tenant', %s)",
        (RECORDS,),
    )
    connection.execute(
        """
        INSERT INTO memory.propositions (
            tenant_id, proposition_id, meaning, normalized_meaning, access_compartments,
            proposition_version, created_by_run, created_at, created_semantic_version
        )
        SELECT 'scale-tenant', 'p-' || item,
               CASE
                   WHEN item = 99999 THEN 'Hidden rarezephyrneedle scale record.'
                   WHEN item = 99997 THEN 'Visible rarezephyrneedle scale record.'
                   ELSE 'ordinary scale proposition ' || item
               END,
               CASE
                   WHEN item = 99999 THEN 'hidden rarezephyrneedle scale record.'
                   WHEN item = 99997 THEN 'visible rarezephyrneedle scale record.'
                   ELSE 'ordinary scale proposition ' || item
               END,
               CASE WHEN item = 99999 THEN ARRAY['legal']::text[] ELSE '{}'::text[] END,
               1, 'scale-seed', now(), item
        FROM generate_series(1, %s) AS item
        """,
        (RECORDS,),
    )
    connection.execute(
        """
        INSERT INTO memory.proposition_evidence (
            tenant_id, proposition_id, evidence_id, role, linked_at, linked_semantic_version
        )
        SELECT 'scale-tenant', 'p-' || item, 'e-' || item, 'basis', now(), item
        FROM generate_series(1, %s) AS item
        """,
        (RECORDS,),
    )
    connection.execute("INSERT INTO evidence.document_catalog_versions VALUES ('scale-tenant', 1)")
    connection.execute(
        "INSERT INTO evidence.document_entitlement_versions VALUES ('scale-tenant', 1)"
    )
    connection.execute(
        """
        INSERT INTO evidence.document_revisions (
            tenant_id, source_instance_id, document_key, revision_key, revision_order, title,
            source_locator, mime_type, raw_content_digest, normalized_content_digest,
            normalizer_policy_id, normalizer_policy_digest, manifest_digest, section_count,
            normalized_character_count, is_deleted, recorded_at
        ) VALUES (
            'scale-tenant', 'scale-source', 'scale-document', 'r1', 1, 'Scale Document',
            'scale://document', 'text/plain', repeat('0', 64), repeat('0', 64),
            'scale-direct-seed-v1', repeat('0', 64), repeat('0', 64), %s,
            (SELECT sum(length(content)) FROM evidence.items WHERE tenant_id = 'scale-tenant'),
            false, now()
        )
        """,
        (RECORDS,),
    )
    connection.execute(
        """
        INSERT INTO evidence.document_revision_sections (
            tenant_id, source_instance_id, document_key, revision_key, section_key, ordinal,
            heading_path, heading_text, section_kind, evidence_id, content_digest,
            native_block_ids, source_locator, alignment, change_kind
        )
        SELECT 'scale-tenant', 'scale-source', 'scale-document', 'r1',
               'section-' || item, item, ARRAY['Section ' || item]::text[],
               'Section ' || item, 'text', 'e-' || item, repeat('0', 64),
               ARRAY['block-' || item]::text[], 'scale://' || item, 'new', 'added'
        FROM generate_series(1, %s) AS item
        """,
        (RECORDS,),
    )
    connection.execute(
        """
        INSERT INTO evidence.document_head_transitions VALUES (
            'scale-tenant', 'scale-source', 'scale-document', 1, 1, 'r1', true, now()
        )
        """
    )
    connection.execute(
        """
        INSERT INTO evidence.document_entitlement_transitions (
            tenant_id, source_instance_id, document_key, entitlement_version, capability,
            tenant_visible, is_active, acl_digest, observed_at, recorded_at
        ) VALUES (
            'scale-tenant', 'scale-source', 'scale-document', 1, 'coarse_organization',
            true, true, repeat('0', 64), now(), now()
        )
        """
    )
    connection.execute(
        """
        INSERT INTO evidence.document_entitlement_heads (
            tenant_id, source_instance_id, document_key, entitlement_version, capability,
            tenant_visible, is_active, acl_digest, updated_at, last_observed_at
        ) VALUES (
            'scale-tenant', 'scale-source', 'scale-document', 1, 'coarse_organization',
            true, true, repeat('0', 64), now(), now()
        )
        """
    )
    connection.execute(
        """
        INSERT INTO evidence.document_heads VALUES (
            'scale-tenant', 'scale-source', 'scale-document', 'r1', 1, 1, 1, true, now()
        )
        """
    )
    connection.execute("ANALYZE evidence.items")
    connection.execute("ANALYZE evidence.document_revision_sections")
    connection.execute("ANALYZE memory.propositions")
    connection.commit()


def _plans(
    connect: Callable[[], psycopg.Connection[tuple[object, ...]]],
) -> dict[str, str]:
    with connect() as connection:
        evidence = connection.execute(
            """
            EXPLAIN SELECT evidence_id FROM evidence.items
            WHERE tenant_id = 'scale-tenant'
              AND to_tsvector('simple', content) @@ plainto_tsquery('simple', 'rarezephyrneedle')
            LIMIT 20
            """
        ).fetchall()
        proposition = connection.execute(
            """
            EXPLAIN SELECT proposition_id FROM memory.propositions
            WHERE tenant_id = 'scale-tenant'
              AND to_tsvector('simple', meaning) @@ plainto_tsquery('simple', 'rarezephyrneedle')
            LIMIT 20
            """
        ).fetchall()
    return {
        "evidence": "\n".join(str(row[0]) for row in evidence),
        "proposition": "\n".join(str(row[0]) for row in proposition),
    }


def _active_document_sections(
    connect: Callable[[], psycopg.Connection[tuple[object, ...]]],
) -> int:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT count(*)
            FROM evidence.document_heads AS head
            JOIN evidence.document_revision_sections AS section
              ON section.tenant_id = head.tenant_id
             AND section.source_instance_id = head.source_instance_id
             AND section.document_key = head.document_key
             AND section.revision_key = head.current_revision_key
            WHERE head.tenant_id = 'scale-tenant' AND head.is_active
            """
        ).fetchone()
    assert row is not None
    value = row[0]
    if not isinstance(value, int):
        raise TypeError("active document section count was not an integer")
    return value


def _access_digest(principal: PrincipalContext) -> str:
    payload = json.dumps(
        [
            str(principal.tenant_id),
            str(principal.principal_id),
            principal.policy_version,
            sorted(principal.compartments),
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(payload).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
