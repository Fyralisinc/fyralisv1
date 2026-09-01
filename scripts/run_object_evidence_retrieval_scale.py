#!/usr/bin/env python3
"""Run the provider-free Object-to-Evidence physical scale assay."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import psycopg
from psycopg import sql

from fyralis.foundation import ObjectId, PrincipalContext, PrincipalId, RunId, TenantId
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    PostgresRetrieval,
    RetrievalBudget,
    RetrievalSnapshot,
)
from scripts.migrate import apply_migrations

TENANT = TenantId("object-evidence-scale")
PRINCIPAL = PrincipalContext(
    tenant_id=TENANT,
    principal_id=PrincipalId("object-evidence-scale-public"),
    policy_version=1,
)
CATEGORY_A = 97
CATEGORY_B = 89
CATEGORY_C = 83
BASE_BINDINGS_PER_EVIDENCE = 4
CORRECTION_EVERY = 20
SPECIAL_OBJECTS = (
    "obj-common",
    "obj-rare",
    "obj-unused",
    "obj-merge-legacy",
    "obj-merge-middle",
    "obj-merge-current",
    "obj-correction-old",
    "obj-correction-current",
    "obj-correction-routine",
    "obj-ambiguous-old",
    "obj-ambiguous-a",
    "obj-ambiguous-b",
    "obj-unresolved-old",
)
OBJECT_COUNT = len(SPECIAL_OBJECTS) + CATEGORY_A + CATEGORY_B + CATEGORY_C
OBJECT_CUTOFF_VERSION = OBJECT_COUNT + 2


def main() -> int:
    args = _arguments()
    database = f"fyralis_object_evidence_scale_{uuid.uuid4().hex[:12]}"
    database_url = f"postgresql:///{database}"
    started = time.perf_counter()
    status = "failed"
    receipt: dict[str, Any] = {}
    try:
        implementation = _implementation_identity()
        _create_database(database)
        with psycopg.connect(database_url) as connection:
            connection.execute("SET synchronous_commit = off")
            apply_migrations(connection)
            seed = _seed(connection, args.records)
        connect = _connection_factory(database_url)
        snapshot = _snapshot(args.records)
        retrieval = PostgresRetrieval(connect)
        cases = _run_cases(retrieval, snapshot, args.records)
        replay_cases = _run_cases(retrieval, snapshot, args.records)
        plans = _plans(connect, args.records)
        counts = _counts(connect)
        failed_invariants = _failed_invariants(args.records, cases, plans, counts)
        if implementation["executable_dirty"]:
            failed_invariants.append("clean_committed_executable_bytes")
        case_digest = _digest(_without_diagnostics(cases))
        replay_digest = _digest(_without_diagnostics(replay_cases))
        if case_digest != replay_digest:
            failed_invariants.append("byte_stable_case_replay")
        status = "passed" if not failed_invariants else "failed"
        receipt = {
            "schema_version": 1,
            "kind": "object_evidence_five_million_physical_assay",
            "evaluator_version": "object-evidence-physical-evaluator-v3",
            "status": status,
            "created_at": datetime.now(UTC).isoformat(),
            "database": database,
            "database_retained": bool(args.retain_database or failed_invariants),
            "provider_calls": 0,
            "implementation": implementation,
            "fixture": seed,
            "counts": counts,
            "cases": cases,
            "replay": {
                "first_case_digest": case_digest,
                "second_case_digest": replay_digest,
                "byte_stable": case_digest == replay_digest,
            },
            "candidate_bounds": {
                "result_limit": 1,
                "candidate_work_limit": 80,
                "formula": "min(400, max(80, max_candidates * 4))",
                "four_group_probe_limit": 20,
                "merged_group_formula": (
                    "one equality-index probe per member; multi-member probe and sentinel rows "
                    "share the fixed group limit"
                ),
            },
            "plans": plans,
            "failed_invariants": failed_invariants,
            "elapsed_ms": round((time.perf_counter() - started) * 1_000, 3),
            "proof_boundary": (
                "provider-free PostgreSQL candidate scale only; bulk schema-valid binding rows "
                "do not prove five million application writes or live-model quality"
            ),
        }
        receipt["receipt_digest"] = _digest(receipt)
        rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered)
        print(rendered, end="")
        return 0 if status == "passed" else 1
    except (Exception, KeyboardInterrupt) as error:
        receipt = {
            "schema_version": 1,
            "kind": "object_evidence_five_million_physical_assay",
            "evaluator_version": "object-evidence-physical-evaluator-v3",
            "status": "failed",
            "database": database,
            "database_retained": True,
            "provider_calls": 0,
            "error_type": type(error).__name__,
            "error_message": str(error),
            "elapsed_ms": round((time.perf_counter() - started) * 1_000, 3),
        }
        receipt["receipt_digest"] = _digest(receipt)
        rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered)
        print(rendered, end="")
        return 1
    finally:
        should_retain = args.retain_database or status != "passed"
        if not should_retain:
            _drop_database(database)


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=int, default=50_000)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--retain-database", action="store_true")
    args = parser.parse_args()
    if args.records < 1_000:
        parser.error("--records must be at least 1000")
    if args.records % 1_000:
        parser.error("--records must be divisible by 1000 for the frozen fixture")
    return args


def _create_database(database: str) -> None:
    try:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    except psycopg.OperationalError as error:
        raise RuntimeError("Object Evidence scale proof requires local PostgreSQL") from error


def _drop_database(database: str) -> None:
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))


def _connection_factory(
    database_url: str,
) -> Callable[[], psycopg.Connection[tuple[object, ...]]]:
    def connect() -> psycopg.Connection[tuple[object, ...]]:
        return psycopg.connect(database_url)

    return connect


def _seed(connection: psycopg.Connection[tuple[object, ...]], records: int) -> dict[str, Any]:
    seed_started = time.perf_counter()
    correction_count = records // CORRECTION_EVERY
    final_binding_sequence = records * BASE_BINDINGS_PER_EVIDENCE + correction_count
    connection.execute(
        """
        INSERT INTO evidence.source_descriptors (
            tenant_id, source_instance_id, descriptor_version, source_type, semantic_role,
            authority_notes, freshness_notes, revision_capability, payload_digest, registered_at
        ) VALUES (
            %s, 'scale-source', 1, 'synthetic', 'physical Object candidate fixture',
            'authoritative only for the frozen assay', 'fixed', 'immutable_event', %s, now()
        )
        """,
        (str(TENANT), "0" * 64),
    )
    connection.execute(
        "INSERT INTO evidence.tenant_sequences VALUES (%s, %s)",
        (str(TENANT), records),
    )
    connection.execute(
        "INSERT INTO objects.registry_versions VALUES (%s, %s)",
        (str(TENANT), OBJECT_CUTOFF_VERSION),
    )
    connection.execute(
        "INSERT INTO objects.binding_sequences VALUES (%s, %s)",
        (str(TENANT), final_binding_sequence),
    )
    connection.execute(
        "INSERT INTO memory.tenant_versions VALUES (%s, 0)",
        (str(TENANT),),
    )
    connection.execute(
        "INSERT INTO evidence.document_catalog_versions VALUES (%s, 0)",
        (str(TENANT),),
    )
    connection.execute(
        "INSERT INTO evidence.document_entitlement_versions VALUES (%s, 0)",
        (str(TENANT),),
    )
    _seed_objects(connection)
    connection.execute(
        """
        INSERT INTO objects.object_merges (
            tenant_id, merge_id, source_object_id, target_object_id,
            object_registry_version, created_at
        ) VALUES
            (%s, 'merge-legacy-middle', 'obj-merge-legacy', 'obj-merge-middle', %s, now()),
            (%s, 'merge-middle-current', 'obj-merge-middle', 'obj-merge-current', %s, now())
        """,
        (
            str(TENANT),
            OBJECT_COUNT + 1,
            str(TENANT),
            OBJECT_CUTOFF_VERSION,
        ),
    )
    connection.execute(
        """
        INSERT INTO evidence.items (
            tenant_id, evidence_id, evidence_sequence, source_instance_id,
            source_descriptor_version, source_item_key, revision_key, evidence_kind, content,
            author_locator, source_locator, access_compartments, attributes,
            stable_payload_digest, recorded_at, historical_no_semantic_route
        )
        SELECT %s, 'e-' || item, item, 'scale-source', 1, 'item-' || item, 'r1',
               'event', 'Object candidate scale record ' || item, 'scale:author',
               'scale://' || item,
               CASE WHEN item %% 1000 = 0 THEN ARRAY['legal']::text[] ELSE '{}'::text[] END,
               '[]'::jsonb, repeat('0', 64), now(), false
        FROM generate_series(1, %s) AS item
        """,
        (str(TENANT), records),
    )
    connection.execute(
        """
        INSERT INTO objects.evidence_binding_decisions (
            tenant_id, binding_id, evidence_id, mention_text, mention_start, mention_end,
            resolution_kind, resolver_version, binding_sequence, object_registry_version,
            supersedes_binding_id, created_at
        )
        SELECT %s, 'b-' || item || '-' || slot, 'e-' || item,
               'slot-' || slot, slot * 2, slot * 2 + 1, 'resolved',
               'physical-scale-v2', (item - 1) * %s + slot + 1, %s, NULL, now()
        FROM generate_series(1, %s) AS item
        CROSS JOIN generate_series(0, %s) AS slot
        """,
        (
            str(TENANT),
            BASE_BINDINGS_PER_EVIDENCE,
            OBJECT_CUTOFF_VERSION,
            records,
            BASE_BINDINGS_PER_EVIDENCE - 1,
        ),
    )
    connection.execute(
        """
        INSERT INTO objects.evidence_binding_objects (
            tenant_id, binding_id, object_id, ordinal
        )
        SELECT %s, 'b-' || item || '-' || slot,
               CASE slot
                   WHEN 0 THEN 'obj-common'
                   WHEN 1 THEN 'obj-a-' || lpad((item %% %s)::text, 3, '0')
                   WHEN 2 THEN 'obj-b-' || lpad((item %% %s)::text, 3, '0')
                   ELSE
                       CASE
                           WHEN item = %s - 1 THEN 'obj-rare'
                           WHEN item = %s - 2 THEN 'obj-merge-legacy'
                           WHEN item = %s - 40 THEN 'obj-correction-old'
                           WHEN item = %s - 100 THEN 'obj-ambiguous-old'
                           WHEN item = %s - 80 THEN 'obj-unresolved-old'
                           ELSE 'obj-c-' || lpad((item %% %s)::text, 3, '0')
                       END
               END,
               0
        FROM generate_series(1, %s) AS item
        CROSS JOIN generate_series(0, %s) AS slot
        """,
        (
            str(TENANT),
            CATEGORY_A,
            CATEGORY_B,
            records,
            records,
            records,
            records,
            records,
            CATEGORY_C,
            records,
            BASE_BINDINGS_PER_EVIDENCE - 1,
        ),
    )
    connection.execute(
        """
        INSERT INTO objects.evidence_binding_decisions (
            tenant_id, binding_id, evidence_id, mention_text, mention_start, mention_end,
            resolution_kind, resolver_version, binding_sequence, object_registry_version,
            supersedes_binding_id, created_at
        )
        SELECT %s, 'bc-' || item || '-3', 'e-' || item, 'slot-3', 6, 7,
               CASE
                   WHEN item %% 100 = 0 THEN 'ambiguous'
                   WHEN item %% 100 = 20 THEN 'unresolved'
                   ELSE 'resolved'
               END,
               'physical-scale-correction-v2', %s + item / %s, %s,
               'b-' || item || '-3', now()
        FROM generate_series(%s, %s, %s) AS item
        """,
        (
            str(TENANT),
            records * BASE_BINDINGS_PER_EVIDENCE,
            CORRECTION_EVERY,
            OBJECT_CUTOFF_VERSION,
            CORRECTION_EVERY,
            records,
            CORRECTION_EVERY,
        ),
    )
    connection.execute(
        """
        INSERT INTO objects.evidence_binding_objects (
            tenant_id, binding_id, object_id, ordinal
        )
        SELECT %s, 'bc-' || item || '-3',
               CASE WHEN item = %s - 40
                    THEN 'obj-correction-current'
                    ELSE 'obj-correction-routine'
               END,
               0
        FROM generate_series(%s, %s, %s) AS item
        WHERE item %% 100 IN (40, 60, 80)
        UNION ALL
        SELECT %s, 'bc-' || item || '-3',
               CASE ordinal WHEN 0 THEN 'obj-ambiguous-a' ELSE 'obj-ambiguous-b' END,
               ordinal
        FROM generate_series(%s, %s, %s) AS item
        CROSS JOIN generate_series(0, 1) AS ordinal
        WHERE item %% 100 = 0
        """,
        (
            str(TENANT),
            records,
            CORRECTION_EVERY,
            records,
            CORRECTION_EVERY,
            str(TENANT),
            CORRECTION_EVERY,
            records,
            CORRECTION_EVERY,
        ),
    )
    connection.execute(
        """
        INSERT INTO objects.current_evidence_bindings (
            tenant_id, evidence_id, mention_start, mention_end, binding_id, updated_at
        )
        SELECT %s, 'e-' || item, slot * 2, slot * 2 + 1,
               CASE
                   WHEN slot = 3 AND item %% %s = 0 THEN 'bc-' || item || '-3'
                   ELSE 'b-' || item || '-' || slot
               END,
               now()
        FROM generate_series(1, %s) AS item
        CROSS JOIN generate_series(0, %s) AS slot
        """,
        (
            str(TENANT),
            CORRECTION_EVERY,
            records,
            BASE_BINDINGS_PER_EVIDENCE - 1,
        ),
    )
    connection.execute(
        """
        INSERT INTO objects.evidence_object_postings (
            tenant_id, object_id, evidence_id, evidence_sequence, mention_start, mention_end,
            binding_id, valid_from_binding_sequence, valid_until_binding_sequence
        )
        WITH versioned AS (
            SELECT decision.*,
                   lead(decision.binding_sequence) OVER (
                       PARTITION BY decision.tenant_id, decision.evidence_id,
                                    decision.mention_start, decision.mention_end
                       ORDER BY decision.binding_sequence, decision.binding_id
                   ) AS next_binding_sequence
            FROM objects.evidence_binding_decisions AS decision
            WHERE decision.tenant_id = %s
        )
        SELECT binding.tenant_id, binding.object_id, decision.evidence_id,
               evidence.evidence_sequence, decision.mention_start, decision.mention_end,
               decision.binding_id, decision.binding_sequence, decision.next_binding_sequence
        FROM objects.evidence_binding_objects AS binding
        JOIN versioned AS decision
          ON decision.tenant_id = binding.tenant_id
         AND decision.binding_id = binding.binding_id
        JOIN evidence.items AS evidence
          ON evidence.tenant_id = decision.tenant_id
         AND evidence.evidence_id = decision.evidence_id
        WHERE binding.tenant_id = %s
          AND decision.resolution_kind = 'resolved'
        """,
        (str(TENANT), str(TENANT)),
    )
    for table in (
        "evidence.items",
        "objects.objects",
        "objects.evidence_binding_decisions",
        "objects.evidence_binding_objects",
        "objects.evidence_object_postings",
    ):
        connection.execute(sql.SQL("ANALYZE {}").format(sql.SQL(table)))
    connection.commit()
    return {
        "version": "object-evidence-physical-v2",
        "records": records,
        "binding_decisions": records * BASE_BINDINGS_PER_EVIDENCE + correction_count,
        "binding_objects": records * BASE_BINDINGS_PER_EVIDENCE + correction_count,
        "postings": records * BASE_BINDINGS_PER_EVIDENCE + (records * 3 // 100),
        "current_binding_heads": records * BASE_BINDINGS_PER_EVIDENCE,
        "correction_count": correction_count,
        "objects": OBJECT_COUNT,
        "object_merges": 2,
        "restricted_every": 1000,
        "seed_digest": _digest(
            {
                "version": "object-evidence-physical-v2",
                "records": records,
                "categories": [CATEGORY_A, CATEGORY_B, CATEGORY_C],
                "bindings_per_evidence": BASE_BINDINGS_PER_EVIDENCE,
                "correction_every": CORRECTION_EVERY,
            }
        ),
        "seed_elapsed_ms": round((time.perf_counter() - seed_started) * 1_000, 3),
        "binding_boundary": "four distinct resolved mention decisions per Evidence",
    }


def _seed_objects(connection: psycopg.Connection[tuple[object, ...]]) -> None:
    names = list(SPECIAL_OBJECTS)
    names.extend(f"obj-a-{item:03d}" for item in range(CATEGORY_A))
    names.extend(f"obj-b-{item:03d}" for item in range(CATEGORY_B))
    names.extend(f"obj-c-{item:03d}" for item in range(CATEGORY_C))
    assert len(names) == OBJECT_COUNT
    with connection.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO objects.objects (
                tenant_id, object_id, object_kind, canonical_name, normalized_name,
                object_version, created_at, created_registry_version
            ) VALUES (%s, %s, 'other', %s, %s, %s, now(), %s)
            """,
            (
                (str(TENANT), name, name, name, ordinal, ordinal)
                for ordinal, name in enumerate(names, start=1)
            ),
        )


def _snapshot(
    records: int,
    *,
    binding_cutoff_sequence: int | None = None,
    object_cutoff_version: int = OBJECT_CUTOFF_VERSION,
) -> RetrievalSnapshot:
    final_binding_sequence = records * BASE_BINDINGS_PER_EVIDENCE + records // CORRECTION_EVERY
    return RetrievalSnapshot(
        scope_id=RunId("object-evidence-scale"),
        frozen_at=datetime.now(UTC),
        evidence_cutoff_sequence=records,
        semantic_cutoff_version=0,
        object_cutoff_version=object_cutoff_version,
        binding_cutoff_sequence=(
            final_binding_sequence if binding_cutoff_sequence is None else binding_cutoff_sequence
        ),
        document_catalog_version=0,
        document_entitlement_version=0,
        access_policy_version=PRINCIPAL.policy_version,
        access_scope_digest=_access_digest(PRINCIPAL),
    )


def _run_cases(
    retrieval: PostgresRetrieval, snapshot: RetrievalSnapshot, records: int
) -> dict[str, Any]:
    target = records - 1
    target_objects = (
        "obj-common",
        f"obj-a-{target % CATEGORY_A:03d}",
        f"obj-b-{target % CATEGORY_B:03d}",
        "obj-rare",
    )
    correction_item = records - 40
    ambiguous_item = records - 100
    unresolved_item = records - 80
    cases = {
        "common": (snapshot, (ObjectId("obj-common"),)),
        "rare": (snapshot, (ObjectId("obj-rare"),)),
        "four_object_intersection": (
            snapshot,
            tuple(ObjectId(item) for item in target_objects),
        ),
        "no_match": (snapshot, (ObjectId("obj-unused"),)),
        "merge_before": (
            _snapshot(records, object_cutoff_version=OBJECT_COUNT),
            (ObjectId("obj-merge-legacy"),),
        ),
        "merge_after": (snapshot, (ObjectId("obj-merge-current"),)),
        "correction_before": (
            _snapshot(
                records,
                binding_cutoff_sequence=_correction_sequence(records, correction_item) - 1,
            ),
            (ObjectId("obj-correction-old"),),
        ),
        "correction_after": (snapshot, (ObjectId("obj-correction-current"),)),
        "correction_old_after": (snapshot, (ObjectId("obj-correction-old"),)),
        "ambiguous_before": (
            _snapshot(
                records,
                binding_cutoff_sequence=_correction_sequence(records, ambiguous_item) - 1,
            ),
            (ObjectId("obj-ambiguous-old"),),
        ),
        "ambiguous_after": (snapshot, (ObjectId("obj-ambiguous-old"),)),
        "unresolved_before": (
            _snapshot(
                records,
                binding_cutoff_sequence=_correction_sequence(records, unresolved_item) - 1,
            ),
            (ObjectId("obj-unresolved-old"),),
        ),
        "unresolved_after": (snapshot, (ObjectId("obj-unresolved-old"),)),
    }
    results: dict[str, Any] = {}
    for name, (case_snapshot, object_ids) in cases.items():
        started = time.perf_counter()
        context = retrieval.bootstrap(
            TENANT,
            PRINCIPAL,
            BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=case_snapshot.scope_id,
                snapshot=case_snapshot,
                question="xylophone",
                object_ids=object_ids,
                budget=RetrievalBudget(max_results=1, max_characters=20_000),
            ),
        )
        results[name] = {
            "object_ids": [str(item) for item in object_ids],
            "evidence_contents": sorted(item.content for item in context.visible_evidence),
            "omissions": list(context.retrieval_coverage.omissions),
            "elapsed_ms": round((time.perf_counter() - started) * 1_000, 3),
            "context_characters": context.budget_report.consumed_characters,
        }
    results["expected_target_evidence_id"] = f"e-{target}"
    results["expected_target_content"] = f"Object candidate scale record {target}"
    results["expected_merge_content"] = f"Object candidate scale record {records - 2}"
    results["expected_correction_content"] = f"Object candidate scale record {correction_item}"
    results["expected_ambiguous_content"] = f"Object candidate scale record {ambiguous_item}"
    results["expected_unresolved_content"] = f"Object candidate scale record {unresolved_item}"
    return results


def _correction_sequence(records: int, item: int) -> int:
    return records * BASE_BINDINGS_PER_EVIDENCE + item // CORRECTION_EVERY


def _plans(
    connect: Callable[[], psycopg.Connection[tuple[object, ...]]], records: int
) -> dict[str, Any]:
    binding_cutoff = records * BASE_BINDINGS_PER_EVIDENCE + records // CORRECTION_EVERY
    target = records - 1
    window_cases = {
        "common": ("obj-common", 81),
        "rare": ("obj-rare", 81),
        "no_match": ("obj-unused", 81),
        "merged_lineage_current": ("obj-merge-current", 14),
        "merged_lineage_legacy": ("obj-merge-legacy", 14),
        "merged_lineage_middle": ("obj-merge-middle", 14),
        "resolved_correction": ("obj-correction-current", 81),
    }
    documents: dict[str, dict[str, Any]] = {}
    with connect() as connection:
        for name, (object_id, query_limit) in window_cases.items():
            plan_row = connection.execute(
                """
                EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
                WITH bounded AS MATERIALIZED (
                    SELECT posting.evidence_id, posting.evidence_sequence
                    FROM objects.evidence_object_postings AS posting
                    WHERE posting.tenant_id = %s
                      AND posting.object_id = %s
                      AND posting.evidence_sequence <= %s
                      AND posting.valid_from_binding_sequence <= %s
                      AND (
                          posting.valid_until_binding_sequence IS NULL
                          OR posting.valid_until_binding_sequence > %s
                      )
                    ORDER BY posting.evidence_sequence DESC, posting.evidence_id
                    LIMIT %s
                )
                SELECT bounded.evidence_id,
                       bounded.evidence_sequence,
                       evidence.access_compartments <@ '{}'::text[] AS compartment_visible
                FROM bounded
                JOIN evidence.items AS evidence
                  ON evidence.tenant_id = %s
                 AND evidence.evidence_id = bounded.evidence_id
                ORDER BY bounded.evidence_sequence DESC, bounded.evidence_id
                """,
                (
                    str(TENANT),
                    object_id,
                    records,
                    binding_cutoff,
                    binding_cutoff,
                    query_limit,
                    str(TENANT),
                ),
            ).fetchone()
            assert plan_row is not None
            documents[name] = cast(list[dict[str, Any]], plan_row[0])[0]
        membership_row = connection.execute(
            """
            EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
            SELECT DISTINCT posting.evidence_id
            FROM objects.evidence_object_postings AS posting
            WHERE posting.tenant_id = %s
              AND posting.evidence_id = ANY(%s::text[])
              AND posting.object_id = ANY(%s::text[])
              AND posting.evidence_sequence <= %s
              AND posting.valid_from_binding_sequence <= %s
              AND (
                  posting.valid_until_binding_sequence IS NULL
                  OR posting.valid_until_binding_sequence > %s
              )
            """,
            (
                str(TENANT),
                [f"e-{target}"],
                ["obj-common"],
                records,
                binding_cutoff,
                binding_cutoff,
            ),
        ).fetchone()
        assert membership_row is not None
        documents["four_object_membership"] = cast(list[dict[str, Any]], membership_row[0])[0]
    summaries = {name: _plan_summary(document) for name, document in documents.items()}
    plan_text = json.dumps(documents, sort_keys=True)
    return {
        "cases": documents,
        "summaries": summaries,
        "plan_set_digest": hashlib.sha256(plan_text.encode()).hexdigest(),
        "uses_posting_recent_index": all(
            summary["uses_posting_recent_index"]
            for name, summary in summaries.items()
            if name != "four_object_membership"
        ),
        "uses_posting_evidence_index_for_membership": summaries["four_object_membership"][
            "uses_posting_evidence_index"
        ],
        "contains_sequential_posting_scan": (
            "Seq Scan" in plan_text and "evidence_object_postings" in plan_text
        ),
    }


def _plan_summary(document: dict[str, Any]) -> dict[str, Any]:
    nodes = list(_plan_nodes(document["Plan"]))
    rendered = json.dumps(document, sort_keys=True)
    return {
        "plan_digest": hashlib.sha256(rendered.encode()).hexdigest(),
        "execution_time_ms": document["Execution Time"],
        "planning_time_ms": document["Planning Time"],
        "uses_posting_recent_index": ("evidence_object_postings_object_recent_idx" in rendered),
        "uses_posting_evidence_index": (
            "evidence_object_postings_evidence_snapshot_idx" in rendered
        ),
        "posting_rows": sum(
            int(node.get("Actual Rows", 0)) * int(node.get("Actual Loops", 0))
            for node in nodes
            if node.get("Relation Name") == "evidence_object_postings"
        ),
        "posting_loops": sum(
            int(node.get("Actual Loops", 0))
            for node in nodes
            if node.get("Relation Name") == "evidence_object_postings"
        ),
        "shared_hit_blocks": int(document["Plan"].get("Shared Hit Blocks", 0)),
        "shared_read_blocks": int(document["Plan"].get("Shared Read Blocks", 0)),
        "temp_read_blocks": int(document["Plan"].get("Temp Read Blocks", 0)),
        "temp_written_blocks": int(document["Plan"].get("Temp Written Blocks", 0)),
    }


def _plan_nodes(node: dict[str, Any]) -> list[dict[str, Any]]:
    return [node, *(child for plan in node.get("Plans", []) for child in _plan_nodes(plan))]


def _counts(
    connect: Callable[[], psycopg.Connection[tuple[object, ...]]],
) -> dict[str, Any]:
    relations = (
        "evidence.items",
        "objects.evidence_binding_decisions",
        "objects.evidence_binding_objects",
        "objects.current_evidence_bindings",
        "objects.evidence_object_postings",
    )
    indexes = (
        "objects.evidence_object_postings_object_recent_idx",
        "objects.evidence_object_postings_evidence_snapshot_idx",
        "objects.evidence_binding_decisions_evidence_snapshot_idx",
    )
    with connect() as connection:
        row = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM evidence.items),
                (SELECT count(*) FROM objects.evidence_binding_decisions),
                (SELECT count(*) FROM objects.evidence_binding_objects),
                (SELECT count(*) FROM objects.evidence_object_postings),
                (SELECT count(*) FROM objects.current_evidence_bindings),
                (SELECT count(*) FROM objects.object_merges),
                pg_database_size(current_database())
            """
        ).fetchone()
        relation_sizes = {
            relation: _relation_size(connection, relation, total=True) for relation in relations
        }
        index_sizes = {index: _relation_size(connection, index, total=False) for index in indexes}
        database = connection.execute(
            """
            SELECT version(),
                   current_setting('server_version'),
                   current_setting('shared_buffers'),
                   current_setting('work_mem'),
                   current_setting('effective_cache_size'),
                   current_setting('random_page_cost')
            """
        ).fetchone()
    assert row is not None
    assert database is not None
    return {
        "evidence": cast(int, row[0]),
        "binding_decisions": cast(int, row[1]),
        "binding_objects": cast(int, row[2]),
        "postings": cast(int, row[3]),
        "current_binding_heads": cast(int, row[4]),
        "object_merges": cast(int, row[5]),
        "database_bytes": cast(int, row[6]),
        "relation_bytes": relation_sizes,
        "index_bytes": index_sizes,
        "postgresql": {
            "version": str(database[0]),
            "server_version": str(database[1]),
            "shared_buffers": str(database[2]),
            "work_mem": str(database[3]),
            "effective_cache_size": str(database[4]),
            "random_page_cost": str(database[5]),
        },
    }


def _relation_size(
    connection: psycopg.Connection[tuple[object, ...]], relation: str, *, total: bool
) -> int:
    function = "pg_total_relation_size" if total else "pg_relation_size"
    row = connection.execute(
        f"SELECT {function}(%s::regclass)",
        (relation,),
    ).fetchone()
    assert row is not None
    return cast(int, row[0])


def _failed_invariants(
    records: int,
    cases: dict[str, Any],
    plans: dict[str, Any],
    counts: dict[str, int],
) -> list[str]:
    expected = cases["expected_target_content"]
    failed: list[str] = []
    if cases["common"]["evidence_contents"] != [expected]:
        failed.append("common_object_returns_latest_visible_evidence")
    if cases["rare"]["evidence_contents"] != [expected]:
        failed.append("rare_object_returns_exact_evidence")
    if cases["four_object_intersection"]["evidence_contents"] != [expected]:
        failed.append("four_object_intersection_returns_exact_evidence")
    if cases["no_match"]["evidence_contents"]:
        failed.append("unused_object_returns_no_evidence")
    if cases["merge_before"]["evidence_contents"] != [cases["expected_merge_content"]]:
        failed.append("pre_merge_snapshot_uses_historical_object")
    if cases["merge_after"]["evidence_contents"] != [cases["expected_merge_content"]]:
        failed.append("post_merge_snapshot_uses_representative_object")
    if cases["correction_before"]["evidence_contents"] != [cases["expected_correction_content"]]:
        failed.append("pre_correction_snapshot_uses_superseded_binding")
    if cases["correction_after"]["evidence_contents"] != [cases["expected_correction_content"]]:
        failed.append("post_correction_snapshot_uses_resolved_binding")
    if cases["correction_old_after"]["evidence_contents"]:
        failed.append("post_correction_snapshot_excludes_superseded_object")
    if cases["ambiguous_before"]["evidence_contents"] != [cases["expected_ambiguous_content"]]:
        failed.append("pre_ambiguous_snapshot_uses_resolved_binding")
    if cases["ambiguous_after"]["evidence_contents"]:
        failed.append("ambiguous_current_head_has_no_posting")
    if cases["unresolved_before"]["evidence_contents"] != [cases["expected_unresolved_content"]]:
        failed.append("pre_unresolved_snapshot_uses_resolved_binding")
    if cases["unresolved_after"]["evidence_contents"]:
        failed.append("unresolved_current_head_has_no_posting")
    if "bounded Object posting window omitted older candidates" not in cases["common"]["omissions"]:
        failed.append("popular_object_reports_bounded_window")
    if not plans["uses_posting_recent_index"]:
        failed.append("posting_recent_index_used")
    if not plans["uses_posting_evidence_index_for_membership"]:
        failed.append("posting_evidence_index_used_for_intersection_membership")
    if plans["contains_sequential_posting_scan"]:
        failed.append("no_sequential_posting_scan")
    for name, summary in plans["summaries"].items():
        if summary["posting_rows"] > 81:
            failed.append(f"{name}_posting_rows_within_work_bound")
        if summary["temp_read_blocks"] or summary["temp_written_blocks"]:
            failed.append(f"{name}_has_zero_temporary_io")
    if counts["evidence"] != records:
        failed.append("exact_evidence_count")
    expected_decisions = records * BASE_BINDINGS_PER_EVIDENCE + records // CORRECTION_EVERY
    if counts["binding_decisions"] != expected_decisions:
        failed.append("exact_binding_decision_count")
    if counts["binding_objects"] != expected_decisions:
        failed.append("exact_binding_object_count")
    if counts["postings"] != records * BASE_BINDINGS_PER_EVIDENCE + records * 3 // 100:
        failed.append("exact_posting_count")
    if counts["current_binding_heads"] != records * BASE_BINDINGS_PER_EVIDENCE:
        failed.append("exact_current_binding_head_count")
    if counts["object_merges"] != 2:
        failed.append("exact_object_merge_count")
    return failed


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


def _implementation_identity() -> dict[str, Any]:
    root = Path(__file__).resolve().parents[1]
    files = (
        "migrations/objects/006_evidence_object_postings.sql",
        "migrations/manifest.json",
        "src/fyralis/objects/postgres.py",
        "src/fyralis/retrieval/execution.py",
        "src/fyralis/retrieval/optional_vectors.py",
        "scripts/run_object_evidence_retrieval_scale.py",
    )
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    dirty_paths = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    executable_dirty_paths = [
        item for item in dirty_paths if any(item.endswith(path) for path in files)
    ]
    return {
        "commit": commit,
        "dirty": bool(dirty_paths),
        "dirty_paths": dirty_paths,
        "executable_dirty": bool(executable_dirty_paths),
        "executable_dirty_paths": executable_dirty_paths,
        "clean_committed_executable_bytes": not executable_dirty_paths,
        "file_sha256": {
            item: hashlib.sha256((root / item).read_bytes()).hexdigest() for item in files
        },
    }


def _without_diagnostics(value: object) -> object:
    if isinstance(value, dict):
        return {
            key: _without_diagnostics(item) for key, item in value.items() if key != "elapsed_ms"
        }
    if isinstance(value, list):
        return [_without_diagnostics(item) for item in value]
    return value


def _digest(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(payload).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
