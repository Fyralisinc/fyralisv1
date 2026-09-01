#!/usr/bin/env python3
"""Measure bounded same-Object State-history reads before considering another index."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import subprocess
import time
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import psycopg
from psycopg import Connection, sql

from fyralis.foundation import ObjectId, PrincipalContext, PrincipalId, RunId, TenantId
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop.object_states import (
    PostgresObjectLocalStateStore,
    _access_scope_digest,
)
from scripts.migrate import apply_migrations

ASSAY_VERSION = "state-history-direct-read-v1"
ROOT = Path(__file__).resolve().parents[1]
OBJECT_COUNT = 400
STATE_VERSIONS_PER_OBJECT = 300
TABLE_STATE_ROWS = OBJECT_COUNT * STATE_VERSIONS_PER_OBJECT
CANDIDATE_LIMIT = 256
DIRECT_WARMUPS = 5
DIRECT_SAMPLES = 40
STORE_WARMUPS = 2
STORE_SAMPLES = 12
DIRECT_P95_LIMIT_MS = 25.0
STORE_P95_LIMIT_MS = 750.0
_RUNTIME_FILES = (
    "scripts/run_state_history_direct_read_assay.py",
    "scripts/migrate.py",
    "migrations/manifest.json",
    "migrations/semantic_runs/006_object_local_state.sql",
    "migrations/semantic_runs/008_object_state_formation_context.sql",
    "src/fyralis/semantic_loop/object_states.py",
)
_DIRECT_QUERY = """
    SELECT *
    FROM (
        SELECT *
        FROM semantic_runs.object_local_state_effects
        WHERE tenant_id = %s
          AND object_id = %s
          AND access_scope_digest = %s
          AND state_version < %s
          AND created_at <= %s
        ORDER BY state_version DESC
        LIMIT %s
    ) AS bounded_history
    ORDER BY state_version
"""


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
        ).encode()
    ).hexdigest()


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _runtime_manifest() -> dict[str, object]:
    files = {path: _file_sha256(ROOT / path) for path in _RUNTIME_FILES}
    return {
        "digest": _digest(files),
        "files": files,
        "git_commit": subprocess.run(
            ("git", "rev-parse", "HEAD"),
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip(),
        "git_dirty": bool(
            subprocess.run(
                ("git", "status", "--porcelain"),
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
        ),
    }


def _percentile_nearest_rank(samples: Sequence[float], percentile: float) -> float:
    if not samples:
        raise ValueError("latency samples cannot be empty")
    if not 0 < percentile <= 1:
        raise ValueError("percentile must be in (0, 1]")
    ordered = sorted(samples)
    rank = max(1, math.ceil(percentile * len(ordered)))
    return ordered[rank - 1]


def _latency_summary(samples: Sequence[float]) -> dict[str, object]:
    return {
        "samples": len(samples),
        "minimum_ms": round(min(samples), 3),
        "median_ms": round(_percentile_nearest_rank(samples, 0.5), 3),
        "p95_ms": round(_percentile_nearest_rank(samples, 0.95), 3),
        "maximum_ms": round(max(samples), 3),
        "raw_ms": [round(item, 3) for item in samples],
    }


def _plan_nodes(node: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield node
    for child in node.get("Plans", []):
        if isinstance(child, dict):
            yield from _plan_nodes(child)


def _plan_facts(plan: dict[str, Any]) -> dict[str, object]:
    nodes = tuple(_plan_nodes(plan["Plan"]))
    state_nodes = tuple(
        item for item in nodes if item.get("Relation Name") == "object_local_state_effects"
    )
    index_names = sorted(
        {str(item["Index Name"]) for item in state_nodes if isinstance(item.get("Index Name"), str)}
    )
    sequential_state_scan = any(item.get("Node Type") == "Seq Scan" for item in state_nodes)
    return {
        "state_relation_node_types": sorted({str(item.get("Node Type")) for item in state_nodes}),
        "state_relation_indexes": index_names,
        "state_relation_sequential_scan": sequential_state_scan,
        "index_backed": bool(index_names) and not sequential_state_scan,
        "planning_time_ms": plan.get("Planning Time"),
        "execution_time_ms": plan.get("Execution Time"),
    }


def _summary(
    *,
    direct_latency: dict[str, object],
    store_latency: dict[str, object],
    plan_facts: dict[str, object],
    direct_versions_match: bool,
    store_versions_match: bool,
) -> dict[str, object]:
    direct_fast = cast(float, direct_latency["p95_ms"]) <= DIRECT_P95_LIMIT_MS
    store_fast = cast(float, store_latency["p95_ms"]) <= STORE_P95_LIMIT_MS
    direct_read_passed = (
        bool(plan_facts["index_backed"])
        and direct_fast
        and direct_versions_match
        and store_fast
        and store_versions_match
    )
    return {
        "passed": direct_read_passed,
        "direct_query_index_backed": bool(plan_facts["index_backed"]),
        "direct_query_within_p95_limit": direct_fast,
        "store_load_within_p95_limit": store_fast,
        "direct_versions_match": direct_versions_match,
        "store_versions_match": store_versions_match,
        "new_index_recommended": not (
            bool(plan_facts["index_backed"]) and direct_fast and direct_versions_match
        ),
        "decision": (
            "KEEP_EXISTING_OWNER_VERSION_INDEX"
            if direct_read_passed
            else "MEASURE_FIRST_FAILED_DO_NOT_ADD_INDEX_BLINDLY"
        ),
    }


@contextmanager
def _temporary_database() -> Iterator[str]:
    database = f"fyralis_h6_{uuid.uuid4().hex[:12]}"
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    try:
        yield f"postgresql:///{database}"
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))


def _seed(connection: Connection[tuple[object, ...]], *, created_at: datetime) -> None:
    tenant = "h6-tenant"
    principal = PrincipalContext(
        tenant_id=TenantId(tenant),
        principal_id=PrincipalId("h6-principal"),
        policy_version=1,
    )
    access_scope_digest = _access_scope_digest(principal)
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO evidence.source_descriptors (
                tenant_id, source_instance_id, descriptor_version, source_type,
                semantic_role, authority_notes, freshness_notes, revision_capability,
                payload_digest, registered_at
            ) VALUES (%s, %s, 1, 'synthetic', 'benchmark', 'synthetic', 'frozen',
                      'immutable_event', %s, %s)
            """,
            (tenant, "h6-source", "a" * 64, created_at),
        )
        cursor.execute(
            """
            INSERT INTO evidence.tenant_sequences (tenant_id, last_evidence_sequence)
            VALUES (%s, 1)
            """,
            (tenant,),
        )
        cursor.execute(
            """
            INSERT INTO evidence.items (
                tenant_id, evidence_id, evidence_sequence, source_instance_id,
                source_descriptor_version, source_item_key, revision_key, evidence_kind,
                content, source_locator, access_compartments, attributes,
                stable_payload_digest, recorded_at, historical_no_semantic_route
            ) VALUES (%s, %s, 1, %s, 1, %s, 'r1', 'event', %s, %s, '{}', '[]', %s, %s, false)
            """,
            (
                tenant,
                "h6-evidence",
                "h6-source",
                "h6-item",
                "Synthetic Evidence supporting the bounded direct-read benchmark.",
                "synthetic://h6/evidence",
                "b" * 64,
                created_at,
            ),
        )
        cursor.execute(
            """
            INSERT INTO objects.registry_versions (tenant_id, last_object_version)
            VALUES (%s, %s)
            """,
            (tenant, OBJECT_COUNT),
        )
        with cursor.copy(
            """
            COPY objects.objects (
                tenant_id, object_id, object_kind, canonical_name,
                normalized_name, object_version, created_at, created_registry_version
            ) FROM STDIN
            """
        ) as copy:
            for object_number in range(1, OBJECT_COUNT + 1):
                copy.write_row(
                    (
                        tenant,
                        f"h6-object-{object_number:04d}",
                        "project",
                        f"H6 Object {object_number:04d}",
                        f"h6 object {object_number:04d}",
                        object_number,
                        created_at,
                        object_number,
                    )
                )
        with cursor.copy(
            """
            COPY semantic_runs.runs (
                tenant_id, semantic_run_id, mode, request_digest, context_digest,
                config_digest, provider_id, model_version, prompt_version, protocol_version,
                retrieval_version, visible_handles, status, created_at, updated_at
            ) FROM STDIN
            """
        ) as copy:
            for state_version in range(1, STATE_VERSIONS_PER_OBJECT + 1):
                copy.write_row(
                    (
                        tenant,
                        f"h6-run-{state_version:04d}",
                        "assimilate",
                        "c" * 64,
                        "d" * 64,
                        "e" * 64,
                        "h6-provider-free",
                        "none",
                        "none",
                        "semantic-turn-v1",
                        "none",
                        "{}",
                        "active",
                        created_at,
                        created_at,
                    )
                )
        with cursor.copy(
            """
            COPY semantic_runs.object_local_state_effects (
                tenant_id, semantic_run_id, effect_ordinal, effect_id,
                object_id, access_scope_digest, state_version, prior_state_version,
                object_version, summary, supporting_evidence_ids, prior_effect_digest,
                effect_digest, created_at
            ) FROM STDIN
            """
        ) as copy:
            for state_version in range(1, STATE_VERSIONS_PER_OBJECT + 1):
                for object_number in range(1, OBJECT_COUNT + 1):
                    effect_digest = hashlib.sha256(
                        f"h6:{object_number}:{state_version}".encode()
                    ).hexdigest()
                    copy.write_row(
                        (
                            tenant,
                            f"h6-run-{state_version:04d}",
                            object_number,
                            f"h6-effect-{state_version:04d}-{object_number:04d}",
                            f"h6-object-{object_number:04d}",
                            access_scope_digest,
                            state_version,
                            state_version - 1,
                            object_number,
                            f"H6 bounded State summary version {state_version:04d}.",
                            ["h6-evidence"],
                            None if state_version == 1 else "f" * 64,
                            effect_digest,
                            created_at,
                        )
                    )
        cursor.execute("ANALYZE semantic_runs.object_local_state_effects")
    connection.commit()


def _measure_direct(
    connection: Connection[tuple[object, ...]],
    *,
    frozen_at: datetime,
    access_scope_digest: str,
) -> tuple[list[int], list[float], dict[str, Any], list[dict[str, str]]]:
    params = (
        "h6-tenant",
        f"h6-object-{OBJECT_COUNT:04d}",
        access_scope_digest,
        STATE_VERSIONS_PER_OBJECT,
        frozen_at,
        CANDIDATE_LIMIT,
    )
    with connection.cursor() as cursor:
        for _ in range(DIRECT_WARMUPS):
            cursor.execute(_DIRECT_QUERY, params)
            cursor.fetchall()
        samples: list[float] = []
        versions: list[int] = []
        for _ in range(DIRECT_SAMPLES):
            started = time.perf_counter_ns()
            cursor.execute(_DIRECT_QUERY, params)
            rows = cursor.fetchall()
            samples.append((time.perf_counter_ns() - started) / 1_000_000)
            versions = [int(cast(int, row[6])) for row in rows]
        cursor.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + _DIRECT_QUERY, params)
        explained = cursor.fetchone()
        assert explained is not None and isinstance(explained[0], list)
        plan = cast(dict[str, Any], explained[0][0])
        cursor.execute(
            """
            SELECT indexname, indexdef
            FROM pg_indexes
            WHERE schemaname = 'semantic_runs'
              AND tablename = 'object_local_state_effects'
            ORDER BY indexname
            """
        )
        indexes = [{"name": str(row[0]), "definition": str(row[1])} for row in cursor.fetchall()]
    return versions, samples, plan, indexes


def _measure_store(
    database_url: str,
    *,
    created_at: datetime,
    access_scope_digest: str,
) -> tuple[list[int], list[float]]:
    tenant = TenantId("h6-tenant")
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("h6-principal"),
        policy_version=1,
    )

    def connect() -> Connection[tuple[object, ...]]:
        return psycopg.connect(database_url)

    store = PostgresObjectLocalStateStore(connect)
    object_id = ObjectId(f"h6-object-{OBJECT_COUNT:04d}")
    current = store.load_version(
        tenant,
        principal,
        object_id,
        STATE_VERSIONS_PER_OBJECT,
    )
    if current is None:
        raise RuntimeError("H6 benchmark current State was not loaded")
    snapshot = RetrievalSnapshot(
        scope_id=RunId("h6-direct-read"),
        frozen_at=created_at + timedelta(seconds=1),
        evidence_cutoff_sequence=1,
        semantic_cutoff_version=0,
        object_cutoff_version=OBJECT_COUNT,
        binding_cutoff_sequence=0,
        access_policy_version=1,
        access_scope_digest=access_scope_digest,
        candidate_backend_omission="H6 direct State read does not use embedding candidates",
    )
    for _ in range(STORE_WARMUPS):
        store.load_history(
            tenant,
            principal,
            snapshot,
            current,
            max_candidates=CANDIDATE_LIMIT,
        )
    samples: list[float] = []
    versions: list[int] = []
    for _ in range(STORE_SAMPLES):
        started = time.perf_counter_ns()
        history = store.load_history(
            tenant,
            principal,
            snapshot,
            current,
            max_candidates=CANDIDATE_LIMIT,
        )
        samples.append((time.perf_counter_ns() - started) / 1_000_000)
        versions = [item.state_version for item in history]
    return versions, samples


def build_receipt() -> dict[str, Any]:
    runtime_manifest = _runtime_manifest()
    if runtime_manifest["git_dirty"]:
        raise RuntimeError("H6 direct-read assay requires committed, clean runtime bytes")
    created_at = datetime(2026, 8, 20, 8, 30, tzinfo=UTC)
    principal = PrincipalContext(
        tenant_id=TenantId("h6-tenant"),
        principal_id=PrincipalId("h6-principal"),
        policy_version=1,
    )
    access_scope_digest = _access_scope_digest(principal)
    with _temporary_database() as database_url:
        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)
            _seed(connection, created_at=created_at)
            server_row = connection.execute("SHOW server_version").fetchone()
            assert server_row is not None
            server_version = str(server_row[0])
            direct_versions, direct_samples, plan, indexes = _measure_direct(
                connection,
                frozen_at=created_at + timedelta(seconds=1),
                access_scope_digest=access_scope_digest,
            )
        store_versions, store_samples = _measure_store(
            database_url,
            created_at=created_at,
            access_scope_digest=access_scope_digest,
        )
    expected_versions = list(
        range(
            STATE_VERSIONS_PER_OBJECT - CANDIDATE_LIMIT,
            STATE_VERSIONS_PER_OBJECT,
        )
    )
    direct_latency = _latency_summary(direct_samples)
    store_latency = _latency_summary(store_samples)
    plan_facts = _plan_facts(plan)
    summary = _summary(
        direct_latency=direct_latency,
        store_latency=store_latency,
        plan_facts=plan_facts,
        direct_versions_match=direct_versions == expected_versions,
        store_versions_match=store_versions == expected_versions,
    )
    receipt: dict[str, Any] = {
        "schema_version": 1,
        "kind": "state-history-direct-read-assay",
        "assay_version": ASSAY_VERSION,
        "provider_free": True,
        "semantic_attempts": 0,
        "executed_provider_calls": 0,
        "runtime_manifest": runtime_manifest,
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "cpu_count": os.cpu_count(),
            "postgresql": server_version,
        },
        "scale": {
            "tenants": 1,
            "objects": OBJECT_COUNT,
            "state_versions_per_object": STATE_VERSIONS_PER_OBJECT,
            "object_state_rows": TABLE_STATE_ROWS,
            "bounded_candidate_limit": CANDIDATE_LIMIT,
            "expected_first_version": expected_versions[0],
            "expected_last_version": expected_versions[-1],
        },
        "thresholds": {
            "direct_query_p95_ms": DIRECT_P95_LIMIT_MS,
            "store_load_history_p95_ms": STORE_P95_LIMIT_MS,
        },
        "direct_candidate_read": {
            "latency": direct_latency,
            "returned_versions": direct_versions,
            "plan_facts": plan_facts,
            "plan": plan,
            "available_indexes": indexes,
        },
        "store_load_history": {
            "latency": store_latency,
            "returned_versions": store_versions,
            "includes_object_snapshot_and_per_state_evidence_visibility_checks": True,
        },
        "summary": summary,
        "proof_boundary": (
            "Local provider-free PostgreSQL measurement of the existing bounded direct-read path; "
            "not production latency, deployment, concurrency, or live-model quality proof."
        ),
        "created_at": datetime.now(UTC).isoformat(),
    }
    normalized = cast(
        dict[str, Any],
        json.loads(json.dumps(receipt, ensure_ascii=False, sort_keys=True, default=str)),
    )
    normalized["receipt_digest"] = _digest(normalized)
    return normalized


def _write_immutable(path: Path, rendered: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(rendered)
    except FileExistsError:
        raise RuntimeError(f"refusing to overwrite immutable H6 receipt: {path}") from None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    output = args.output if args.output.is_absolute() else ROOT / args.output
    if output.exists():
        parser.error("--output must name a new immutable receipt")
    receipt = build_receipt()
    _write_immutable(
        output,
        json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n",
    )
    print(json.dumps(receipt["summary"], indent=2, sort_keys=True))
    return 0 if bool(receipt["summary"]["passed"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
