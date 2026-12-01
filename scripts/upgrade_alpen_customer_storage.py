"""Offline dedicated-customer -> native tenant storage conversion.

No compatibility reader, model, provider or source write is installed. Requires exact
source/target OIDs, an empty migrated target, and the frozen source Python/codec path.
A single target transaction is committed only after full transformed-row equality.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import struct
import subprocess
import time
from collections import Counter
from functools import lru_cache
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

RENAME = {
    "evidence.sequence_clock": "evidence.tenant_sequences",
    "memory.version_clock": "memory.tenant_versions",
    "workflow_assimilation.worker_lease": "workflow_assimilation.tenant_leases",
}
# Original remains read-only; exact row roots for these are retained in the receipt.
ARCHIVE = {
    "fyralis_migrations.applied_migrations": "target uses its native migration baseline",
    "deployment.identity": "original installation identity retained in migration receipt",
    "workflow_assimilation.context_revision": "source-only derived context revision clock",
    "semantic_runs.frozen_run_blocks": "reencoded into tenant-scoped shared snapshot blocks",
    "semantic_runs.goal_watch_keys": "dictionary decoded into native ordered watch_keys",
    "retrieval.state_discovery_pins": "source-only derived discovery pin accounting",
    "retrieval.state_embedding_calls": "source cache accounting retained in original and receipt",
    "retrieval.state_embedding_operations": (
        "source cache accounting retained in original and receipt"
    ),
    "retrieval.state_embedding_pins": "source-only derived cache pin accounting",
    "semantic_runs.goal_change_pins": "source-only derived change retention pins",
    "retrieval.state_discovery_results": "derived cache bound to source request/scope digests",
}
DROP = {
    "evidence.items": {"content_search_document"},
    "objects.identity_runs": {"cold_payload", "context_evidence_ids", "trigger_evidence_id"},
    "objects.object_command_receipts": {"cold_payload"},
    "retrieval.state_text_embeddings": {"last_used", "managed"},
    "semantic_runs.object_local_state_effects": {"storage_id"},
    "semantic_runs.runs": {"cold_payload"},
    "semantic_runs.investigations": {"search_document", "resolution_search_document"},
    "workflow_assimilation.shared_identity_sessions": {"cold_payload", "archived_search_count"},
}


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def restore_native_allocators(connection):
    """Restore owned identity and explicit nextval allocators without rewinding either."""
    bindings = connection.execute(
        """SELECT DISTINCT sequence.oid::regclass::text, table_ns.nspname,
            target.relname, attribute.attname
        FROM pg_class sequence
        JOIN (
            SELECT objid AS sequence_id, refobjid AS table_id, refobjsubid AS column_id
            FROM pg_depend WHERE classid='pg_class'::regclass
              AND refclassid='pg_class'::regclass AND deptype IN ('a','i')
            UNION
            SELECT dependency.refobjid, definition.adrelid, definition.adnum
            FROM pg_depend dependency JOIN pg_attrdef definition
              ON dependency.classid='pg_attrdef'::regclass
             AND dependency.objid=definition.oid
            WHERE dependency.refclassid='pg_class'::regclass
        ) binding ON sequence.oid=binding.sequence_id
        JOIN pg_class target ON target.oid=binding.table_id
        JOIN pg_namespace table_ns ON table_ns.oid=target.relnamespace
        JOIN pg_attribute attribute ON attribute.attrelid=target.oid
          AND attribute.attnum=binding.column_id
        WHERE sequence.relkind='S' AND table_ns.nspname NOT LIKE 'pg_%'
        ORDER BY 1"""
    ).fetchall()
    proofs = []
    seen = set()
    for sequence, schema, table, column in bindings:
        assert sequence not in seen, "allocator has multiple column consumers: " + sequence
        seen.add(sequence)
        maximum = connection.execute(
            sql.SQL("SELECT max({}) FROM {}").format(
                sql.Identifier(column), sql.Identifier(schema, table)
            )
        ).fetchone()[0]
        last, called = connection.execute(
            sql.SQL("SELECT last_value,is_called FROM {}").format(
                sql.Identifier(*sequence.split("."))
            )
        ).fetchone()
        if maximum is not None and maximum >= last:
            connection.execute("SELECT setval(%s,%s,true)", (sequence, maximum))
            last, called = maximum, True
        proofs.append(
            {
                "sequence": sequence,
                "table": f"{schema}.{table}",
                "column": column,
                "maximum": maximum,
                "last_value": last,
                "is_called": called,
            }
        )
    return proofs


def logical_digest(table, row):
    if table == "retrieval.state_text_embeddings":
        row = {**row, "embedding": struct.pack("<512d", *row["embedding"]).hex()}
    return digest(row)


def json_packets(rows, maximum_bytes=8 * 1024 * 1024):
    """Bound bulk JSON parameters by bytes, preserving order and oversized single rows."""
    packet = []
    size = 2
    for row in rows:
        added = len(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode()) + 1
        if packet and size + added > maximum_bytes:
            yield packet
            packet = []
            size = 2
        packet.append(row)
        size += added
    if packet:
        yield packet


def relation(name):
    return sql.Identifier(*name.split("."))


def table_names(conn):
    return [
        f"{s}.{t}"
        for s, t in conn.execute(
            "SELECT n.nspname,c.relname FROM pg_class c "
            "JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relkind='r' "
            "AND n.nspname NOT LIKE 'pg_%' AND n.nspname<>'information_schema' ORDER BY 1,2"
        )
    ]


def assert_oid(conn, expected):
    assert (
        conn.execute("SELECT oid FROM pg_database WHERE datname=current_database()").fetchone()[0]
        == expected
    )


def signatures(root):
    """Known typed envelopes only; never guess a tenant for arbitrary company JSON."""
    classes = {}
    for path in (root / "src/fyralis").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.ClassDef):
                continue
            fields = {
                x.target.id: x.value is None
                for x in node.body
                if isinstance(x, ast.AnnAssign) and isinstance(x.target, ast.Name)
            }
            if fields:
                classes[node.name] = (fields, [ast.unparse(x).split(".")[-1] for x in node.bases])

    def inherited(name, seen=frozenset()):
        if name not in classes or name in seen:
            return {}
        fields, bases = classes[name]
        merged = {}
        for base in bases:
            merged.update(inherited(base, seen | {name}))
        merged.update(fields)
        return merged

    result = []
    for name in classes:
        fs = inherited(name)
        if "tenant_id" in fs and name != "AccessLabel":
            result.append(
                (
                    name,
                    set(fs) - {"tenant_id"},
                    {k for k, v in fs.items() if v and k != "tenant_id"},
                )
            )
    return tuple(
        (name, frozenset(fields), frozenset(required)) for name, fields, required in result
    )


@lru_cache(maxsize=2048)
def envelope_matches(sigs, keys):
    return tuple(name for name, fields, required in sigs if required and required <= keys <= fields)


def normalize(value, tenant, scopes, sigs, counters, key=""):
    if isinstance(value, list):
        return [normalize(v, tenant, scopes, sigs, counters, key) for v in value]
    if not isinstance(value, dict):
        return value
    # Evidence attributes and other opaque user payloads are not protocol envelopes.
    out = {}
    for k, v in value.items():
        if k in {"attributes", "raw_payload"}:
            out[k] = v
        elif k == "access_scope_digest" and isinstance(v, str):
            assert v in scopes, ("unknown access scope", v)
            out[k] = scopes[v]
        else:
            out["tenant_visible" if k == "company_visible" else k] = normalize(
                v, tenant, scopes, sigs, counters, k
            )
    if "tenant_id" in out:
        assert out["tenant_id"] == tenant
    elif (key == "access" and set(out) <= {"required_compartments"}) or set(out) == {
        "required_compartments"
    }:
        out["tenant_id"] = tenant
        counters["AccessLabel"] += 1
    else:
        keys = set(out)
        matches = envelope_matches(sigs, frozenset(keys))
        if matches:
            out["tenant_id"] = tenant
            counters["/".join(sorted(matches))] += 1
    return out


def decode(args):
    # Executed with the immutable source runtime and its dependency environment.
    from fyralis.foundation.execution_payload import (
        restore_execution_fields,
        restore_identity_fields,
    )
    from fyralis.semantic_loop.goal_snapshot_storage import (
        unpack_goal_lookups,
        unpack_goal_snapshot,
    )
    from fyralis.semantic_loop.vector_storage import decode_vector

    from fyralis.semantic_loop.frozen_run_storage import unpack_run_snapshot

    def emit(v):
        print(json.dumps(v, ensure_ascii=False, separators=(",", ":")), flush=True)

    with psycopg.connect(dbname=args.source, options="-c default_transaction_read_only=on") as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        assert_oid(conn, args.source_oid)
        principals = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT request_json->'principal' "
                "FROM workflow_assimilation.shared_identity_sessions"
            )
        ]
        emit({"kind": "principals", "value": principals})
        with conn.cursor(row_factory=dict_row) as codec:
            watch = {
                r[0]: {"kind": r[1], "key": r[2]}
                for r in conn.execute("SELECT key_id,kind,key FROM semantic_runs.goal_watch_keys")
            }
            for index, table in enumerate(table_names(conn)):
                emit({"kind": "table", "table": table})
                roots = []
                count = 0
                with conn.cursor(name=f"decode_{index}") as stream:
                    stream.execute(sql.SQL("SELECT to_jsonb(t) FROM {} t").format(relation(table)))
                    # Expanded historical contexts can exceed the JSONB array limit in bulk.
                    packet_size = 1 if table == "semantic_runs.runs" else 64
                    while rows := stream.fetchmany(packet_size):
                        values = []
                        for (raw,) in rows:
                            roots.append(digest(raw))
                            count += 1
                            if table in ARCHIVE:
                                continue
                            row = raw.copy()
                            if row.get("cold_payload") is not None:
                                row["cold_payload"] = bytes.fromhex(row["cold_payload"][2:])
                                row = (
                                    restore_identity_fields(row)
                                    if table == "objects.identity_runs"
                                    else restore_execution_fields(row)
                                )
                                row.pop("cold_payload", None)
                            if table == "semantic_runs.runs":
                                if row.get("object_state_context") is not None:
                                    row["object_state_context"] = unpack_run_snapshot(
                                        codec, row["object_state_context"]
                                    )
                                if row.get("goal_context") is not None:
                                    row["goal_context"] = unpack_goal_snapshot(
                                        codec, row["goal_context"]
                                    )
                                row["goal_lookups"] = unpack_goal_lookups(
                                    codec, row.get("goal_lookups") or []
                                )
                            if table == "workflow_assimilation.shared_identity_sessions":
                                recovery = row["recovery_json"]
                                if recovery.get("goal_lookups"):
                                    recovery["goal_lookups"] = unpack_goal_lookups(
                                        codec, recovery["goal_lookups"]
                                    )
                            if table == "retrieval.state_text_embeddings":
                                row["embedding"] = list(
                                    decode_vector(bytes.fromhex(row["embedding"][2:]))
                                )
                                for key in ("model_digest", "text_digest"):
                                    assert row[key].startswith("\\x") and len(row[key]) == 66
                                    row[key] = row[key][2:]
                            if table == "semantic_runs.goal_gap_changes":
                                row["watch_keys"] = [watch[k] for k in row.pop("watch_key_ids")]
                            values.append(row)
                        if values:
                            emit({"kind": "rows", "table": table, "rows": values})
                emit(
                    {
                        "kind": "end",
                        "table": table,
                        "count": count,
                        "source_root": digest(sorted(roots)),
                    }
                )


def upgrade(args):
    from fyralis.semantic_loop.frozen_run_storage import pack_run_snapshot, unpack_run_snapshot

    root = Path(args.target_runtime) if args.target_runtime else Path(__file__).resolve().parents[1]
    receipt = Path(args.receipt)
    assert not receipt.exists(), "refuse receipt overwrite"
    assert args.source != args.target
    sigs = signatures(root)
    counters = Counter()
    proofs = []
    expected = []
    current = None
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": f"{args.legacy_runtime}/src:{args.legacy_runtime}",
    }
    cmd = [
        args.legacy_python,
        str(Path(__file__).resolve()),
        "--decode",
        "--source",
        args.source,
        "--source-oid",
        str(args.source_oid),
    ]
    start = time.monotonic()
    with psycopg.connect(dbname=args.target) as target:
        assert_oid(target, args.target_oid)
        target.execute("SET LOCAL session_replication_role='replica'")
        target_tables = set(table_names(target))
        for table in target_tables - {"fyralis_migrations.applied_migrations"}:
            assert (
                target.execute(
                    sql.SQL("SELECT count(*) FROM {}").format(relation(table))
                ).fetchone()[0]
                == 0
            ), ("nonempty target", table)
        columns = {}
        for s, t, c, gen, typ in target.execute(
            "SELECT table_schema,table_name,column_name,is_generated,data_type "
            "FROM information_schema.columns WHERE table_schema NOT LIKE 'pg_%' "
            "AND table_schema<>'information_schema' ORDER BY ordinal_position"
        ):
            columns.setdefault(f"{s}.{t}", {})[c] = (gen, typ)
        scopes = {}
        principal_map = {}
        proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, text=True)
        try:
            for line in proc.stdout:
                item = json.loads(line)
                if item["kind"] == "principals":
                    for p in item["value"]:
                        assert "tenant_id" not in p or p["tenant_id"] == args.tenant
                        old_scope = hashlib.sha256(
                            json.dumps(
                                [p["principal_id"], p["policy_version"], sorted(p["compartments"])],
                                ensure_ascii=False,
                                separators=(",", ":"),
                            ).encode()
                        ).hexdigest()
                        # Retain both frozen customer scope and principal digest forms.
                        from fyralis.foundation import PrincipalContext
                        from fyralis.retrieval.postgres import _access_scope_digest

                        newp = {**p, "tenant_id": args.tenant}
                        new_scope = _access_scope_digest(
                            PrincipalContext.model_validate_json(json.dumps(newp))
                        )
                        scopes[old_scope] = new_scope
                        scopes[new_scope] = new_scope
                        scopes[digest(p)] = new_scope
                        principal_map[digest(p)] = digest(newp)
                        principal_map[digest(newp)] = digest(newp)
                    continue
                origin = item["table"]
                dest = RENAME.get(origin, origin)
                if item["kind"] == "table":
                    current = origin
                    expected = []
                    if origin not in ARCHIVE:
                        assert dest in target_tables, ("unhandled source table", origin)
                    continue
                if item["kind"] == "rows":
                    assert current == origin
                    payload = []
                    for raw in item["rows"]:
                        row = {
                            k: v
                            for k, v in raw.items()
                            if k not in DROP.get(origin, set()) and k != "singleton"
                        }
                        if "company_visible" in row:
                            row["tenant_visible"] = row.pop("company_visible")
                        for k, (_, typ) in columns[dest].items():
                            if (
                                k in row
                                and typ == "jsonb"
                                and not (origin == "evidence.items" and k == "attributes")
                            ):
                                row[k] = normalize(row[k], args.tenant, scopes, sigs, counters, k)
                        if "tenant_id" in columns[dest]:
                            row["tenant_id"] = args.tenant
                        if row.get("access_scope_digest") is not None:
                            assert row["access_scope_digest"] in scopes, (
                                origin,
                                "unknown scope",
                                row["access_scope_digest"],
                            )
                            row["access_scope_digest"] = scopes[row["access_scope_digest"]]
                        if row.get("principal_digest") is not None:
                            assert row["principal_digest"] in principal_map, (
                                origin,
                                "unknown principal",
                                row["principal_digest"],
                            )
                            row["principal_digest"] = principal_map[row["principal_digest"]]
                        if origin == "semantic_runs.investigations":
                            row["input_evidence_ids"] = []
                            row["input_object_ids"] = []
                        required = {k for k, (gen, _) in columns[dest].items() if gen != "ALWAYS"}
                        assert set(row) == required, (
                            dest,
                            "unhandled columns",
                            set(row) ^ required,
                        )
                        expected.append(logical_digest(dest, row))
                        if (
                            dest == "semantic_runs.runs"
                            and row.get("object_state_context") is not None
                        ):
                            with target.cursor(row_factory=dict_row) as codec:
                                row["object_state_context"] = pack_run_snapshot(
                                    codec, args.tenant, row["object_state_context"]
                                )
                        payload.append(row)
                    cols = sql.SQL(",").join(map(sql.Identifier, payload[0]))
                    if dest == "retrieval.state_text_embeddings":
                        # JSONB erases IEEE negative zero. Native float8[] adaptation is exact.
                        placeholders = sql.SQL(",").join(sql.Placeholder() for _ in payload[0])
                        with target.cursor() as vector_cursor:
                            vector_cursor.executemany(
                                sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                                    relation(dest), cols, placeholders
                                ),
                                [tuple(row.values()) for row in payload],
                            )
                    else:
                        for packet in json_packets(payload):
                            target.execute(
                                sql.SQL(
                                    "INSERT INTO {} ({}) OVERRIDING SYSTEM VALUE SELECT {} "
                                    "FROM jsonb_populate_recordset(NULL::{},%s)"
                                ).format(relation(dest), cols, cols, relation(dest)),
                                (Jsonb(packet),),
                            )
                elif item["kind"] == "end":
                    proof = {
                        "source": origin,
                        "target": None if origin in ARCHIVE else dest,
                        "rows": item["count"],
                        "source_root": item["source_root"],
                    }
                    if origin in ARCHIVE:
                        proof["archived_in_original"] = ARCHIVE[origin]
                    else:
                        actual = []
                        with target.cursor(name=f"verify_{len(proofs)}") as cur:
                            cur.itersize = 1 if dest == "semantic_runs.runs" else 64
                            if dest == "retrieval.state_text_embeddings":
                                names = list(columns[dest])
                                cur.execute(
                                    sql.SQL("SELECT {} FROM {}").format(
                                        sql.SQL(",").join(map(sql.Identifier, names)),
                                        relation(dest),
                                    )
                                )
                                for values in cur:
                                    actual.append(
                                        logical_digest(dest, dict(zip(names, values, strict=True)))
                                    )
                            else:
                                cur.execute(
                                    sql.SQL("SELECT to_jsonb(t) FROM {} t").format(relation(dest))
                                )
                                for (row,) in cur:
                                    row = {
                                        k: v
                                        for k, v in row.items()
                                        if columns[dest][k][0] != "ALWAYS"
                                    }
                                    if (
                                        dest == "semantic_runs.runs"
                                        and row.get("object_state_context") is not None
                                    ):
                                        with target.cursor(row_factory=dict_row) as codec:
                                            row["object_state_context"] = unpack_run_snapshot(
                                                codec, args.tenant, row["object_state_context"]
                                            )
                                    actual.append(logical_digest(dest, row))
                        assert sorted(actual) == sorted(expected), (
                            dest,
                            "row mismatch",
                            len(actual),
                            len(expected),
                        )
                        assert len(actual) == item["count"]
                        proof["transformed_root"] = digest(sorted(actual))
                        proof["exact_after_declared_transform"] = True
                    proofs.append(proof)
                    print(
                        origin,
                        item["count"],
                        "archived" if origin in ARCHIVE else "verified",
                        flush=True,
                    )
            assert proc.wait() == 0, "decoder failed; import rolled back"
            # Restore native allocators after importing explicit canonical IDs.
            allocators = restore_native_allocators(target)
            target.execute("SET LOCAL session_replication_role='origin'")
            target.commit()
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait()
    result = {
        "status": "imported_native_qualification_pending",
        "source": args.source,
        "source_oid": args.source_oid,
        "target": args.target,
        "target_oid": args.target_oid,
        "tenant": args.tenant,
        "scope_map": scopes,
        "principal_map": principal_map,
        "typed_envelopes": dict(counters),
        "tables": proofs,
        "allocators": allocators,
        "seconds": time.monotonic() - start,
        "company_api_calls": 0,
        "model_calls": 0,
        "driver_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "target_runtime": str(root),
        "legacy_runtime": args.legacy_runtime,
    }
    receipt.write_text(json.dumps(result, indent=2) + "\n")


# These source-only fields are historical acquisition/proposal receipts. They are
# never silently discarded: exact inverse patches are archived and hash checked.
HISTORICAL_AUDIT_FIELDS = frozenset(
    {
        "decision_key",
        "subject",
        "section_count",
        "evidence_ids",
        "excluded_ids",
        "source_read_progress",
        "source_read_offset",
        "source_read_scope_digest",
        "prose_goal_references",
        "issues",
        "after_goal_version",
        "acquisition_hits",
        "discovery_queries",
    }
)


def native_json_contract(adapter, value, tenant):
    """Translate only known historical annotations and required tenant envelopes.

    Business statements, canonical references, enum changes and other validation
    failures cannot be guessed away. Each change has an exact inverse patch.
    """
    import copy

    from pydantic import ValidationError

    try:
        adapter.validate_json(json.dumps(value))
        return value, []
    except ValidationError:
        pass
    original = value
    current = copy.deepcopy(value)
    patches = []

    def resolve(payload, location):
        node = payload
        actual = []
        for key in location:
            if (isinstance(node, dict) and key in node) or (
                isinstance(node, list) and isinstance(key, int) and 0 <= key < len(node)
            ):
                node = node[key]
                actual.append(key)
            elif (
                isinstance(node, dict)
                and isinstance(key, str)
                and any(isinstance(v, str) and v == key for v in node.values())
            ):
                # Pydantic includes an explicit discriminated-union tag in error locations.
                continue
            else:
                raise ValueError(f"unresolved native contract location: {location}")
        return node, actual

    for _ in range(4):
        try:
            adapter.validate_json(json.dumps(current))
            break
        except ValidationError as error:
            errors = error.errors(include_input=False, include_url=False)
            for issue in errors:
                key = issue["loc"][-1] if issue["loc"] else None
                if not (
                    (issue["type"] == "extra_forbidden" and key in HISTORICAL_AUDIT_FIELDS)
                    or (issue["type"] == "missing" and key == "tenant_id")
                ):
                    raise ValueError(f"untranslated native contract: {errors}") from error
            changed = False
            for issue in errors:
                parent, path = resolve(current, issue["loc"][:-1])
                key = issue["loc"][-1]
                assert isinstance(parent, dict)
                if issue["type"] == "extra_forbidden":
                    if key not in parent:
                        continue
                    patches.append(
                        {"path": [*path, key], "operation": "remove", "value": parent.pop(key)}
                    )
                else:
                    if key in parent:
                        assert parent[key] == tenant
                        continue
                    parent[key] = tenant
                    patches.append({"path": [*path, key], "operation": "add_tenant"})
                changed = True
            assert changed, "native normalization made no progress"
    else:
        raise ValueError("native contract normalization exceeded its finite correction limit")
    reconstructed = copy.deepcopy(current)
    for patch in reversed(patches):
        node = reconstructed
        for key in patch["path"][:-1]:
            node = node[key]
        key = patch["path"][-1]
        if patch["operation"] == "remove":
            assert key not in node
            node[key] = patch["value"]
        else:
            assert node.pop(key) == tenant
    assert digest(reconstructed) == digest(original), "historical contract archive is not lossless"
    return current, patches


def verify_historical_identity_output(proof, row, target, target_oid, tenant):
    """Keep completed source-local receipts exact; never invent a mention or quote."""
    if not (
        proof
        and proof.get("status") == "original_identity_protocol_verified"
        and (proof.get("target"), proof.get("target_oid"), proof.get("tenant"))
        == (target, target_oid, tenant)
        and row.get("status") == "completed"
        and row.get("tenant_id") == tenant
        and proof.get("outputs_sha256", {}).get(row.get("command_id")) == digest(row["output_json"])
    ):
        raise ValueError("historical identity receipt lacks exact original-protocol proof")


def normalize_native_storage(args):
    """Offline second gate: native typed reads plus reversible historical annotations."""
    import gzip

    from pydantic import TypeAdapter, ValidationError

    from fyralis.objects import IdentityContext, IdentityOutput
    from fyralis.objects.identity_service import IdentityResult
    from fyralis.objects.types import ObjectCommandResult
    from fyralis.retrieval import RetrievalSnapshot, SearchReplayPayload, SearchRequest
    from fyralis.semantic_loop import GoalLookupReceipt, SemanticRunOutcome, SemanticTurnResponse
    from fyralis.semantic_loop.frozen_run_storage import pack_run_snapshot, unpack_run_snapshot
    from fyralis.semantic_loop.goals import GoalDisposition, GoalSnapshot, GoalVersion
    from fyralis.semantic_loop.investigations import InvestigationActivation
    from fyralis.semantic_loop.object_states import ObjectLocalStateSnapshot

    receipt = Path(args.receipt)
    archive = receipt.with_suffix(".inverse-patches.jsonl.gz")
    assert not receipt.exists() and not archive.exists()
    specs = {
        "semantic_runs.goal_versions": {"record": GoalVersion},
        "semantic_runs.runs": {
            "terminal_outcome": SemanticRunOutcome,
            "object_state_context": ObjectLocalStateSnapshot,
            "goal_context": GoalSnapshot,
            "goal_disposition": GoalDisposition,
            "investigation_context": InvestigationActivation,
            "goal_lookups": list[GoalLookupReceipt],
        },
        "semantic_runs.attempts": {"response_json": SemanticTurnResponse},
        "semantic_runs.searches": {
            "request_json": SearchRequest,
            "replay_payload": SearchReplayPayload,
        },
        "workflow_assimilation.batch_attempts": {
            "retrieval_snapshot": RetrievalSnapshot,
            "outcome": SemanticRunOutcome,
        },
        "workflow_assimilation.batches": {"terminal_outcome": SemanticRunOutcome},
        "workflow_assimilation.shared_identity_sessions": {"snapshot_json": RetrievalSnapshot},
        "objects.identity_runs": {
            "request_json": IdentityContext,
            "output_json": IdentityOutput,
            "result_json": IdentityResult,
        },
        "objects.object_command_receipts": {"result_json": ObjectCommandResult},
    }
    proofs = []
    fields = Counter()
    historical_count = 0
    historical_path = getattr(args, "historical_identity_receipt", None)
    historical_proof = json.loads(Path(historical_path).read_text()) if historical_path else None
    if historical_proof:
        decoder = Path(historical_proof["original_decoder"])
        assert (
            hashlib.sha256(decoder.read_bytes()).hexdigest() == historical_proof["decoder_sha256"]
        )
    started = time.monotonic()
    with psycopg.connect(dbname=args.target) as conn, gzip.open(archive, "xt") as audit:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        assert_oid(conn, args.target_oid)
        for index, (table, columns) in enumerate(specs.items()):
            primary = [
                r[0]
                for r in conn.execute(
                    "SELECT a.attname FROM pg_index i JOIN pg_attribute a "
                    "ON a.attrelid=i.indrelid AND a.attnum=ANY(i.indkey) "
                    "WHERE i.indrelid=%s::regclass AND i.indisprimary "
                    "ORDER BY array_position(i.indkey,a.attnum)",
                    (table,),
                )
            ]
            assert primary and "tenant_id" in primary
            adapters = {column: TypeAdapter(cls) for column, cls in columns.items()}
            count = 0
            changes = 0
            with conn.cursor(name=f"native_contract_{index}", row_factory=dict_row) as cur:
                cur.itersize = 1 if table == "semantic_runs.runs" else 64
                names = list(dict.fromkeys([*primary, *columns]))
                if table == "objects.identity_runs":
                    names.append("status")
                cur.execute(
                    sql.SQL("SELECT {} FROM {} WHERE tenant_id=%s").format(
                        sql.SQL(",").join(map(sql.Identifier, names)), relation(table)
                    ),
                    (args.tenant,),
                )
                for row in cur:
                    count += 1
                    updates = {}
                    for column, adapter in adapters.items():
                        value = row[column]
                        if value is None:
                            continue
                        shared = table == "semantic_runs.runs" and column == "object_state_context"
                        packed = shared and "storage_format" in value
                        if shared:
                            with conn.cursor(row_factory=dict_row) as codec:
                                value = unpack_run_snapshot(codec, args.tenant, value)
                        nested = table == "objects.identity_runs" and column == "request_json"
                        original = value["context"] if nested else value
                        if table == "objects.identity_runs" and column == "output_json":
                            try:
                                adapter.validate_json(json.dumps(original))
                            except ValidationError:
                                verify_historical_identity_output(
                                    historical_proof, row, args.target, args.target_oid, args.tenant
                                )
                                historical_count += 1
                                continue
                        translated, patches = native_json_contract(adapter, original, args.tenant)
                        if not patches and (not shared or packed):
                            continue
                        fields.update(patch["path"][-1] for patch in patches)
                        key = {k: row[k] for k in primary}
                        audit.write(
                            json.dumps(
                                {
                                    "table": table,
                                    "key": key,
                                    "column": column,
                                    "nested_context": nested,
                                    "before_sha256": digest(original),
                                    "after_sha256": digest(translated),
                                    "inverse_patches": patches,
                                },
                                ensure_ascii=False,
                            )
                            + "\n"
                        )
                        if shared:
                            with conn.cursor(row_factory=dict_row) as codec:
                                updates[column] = pack_run_snapshot(codec, args.tenant, translated)
                        else:
                            updates[column] = (
                                {**value, "context": translated} if nested else translated
                            )
                    if updates:
                        statement = sql.SQL("UPDATE {} SET {} WHERE {}").format(
                            relation(table),
                            sql.SQL(",").join(
                                sql.SQL("{}=%s").format(sql.Identifier(k)) for k in updates
                            ),
                            sql.SQL(" AND ").join(
                                sql.SQL("{}=%s").format(sql.Identifier(k)) for k in primary
                            ),
                        )
                        changed = conn.execute(
                            statement,
                            tuple(Jsonb(v) for v in updates.values())
                            + tuple(row[k] for k in primary),
                        ).rowcount
                        assert changed == 1
                        changes += 1
            proofs.append(
                {"table": table, "rows_validated": count, "rows_with_archived_metadata": changes}
            )
            print(table, count, "native contracts checked; annotated rows", changes, flush=True)
        conn.commit()
    result = {
        "status": "native_historical_contracts_normalized",
        "target": args.target,
        "target_oid": args.target_oid,
        "tenant": args.tenant,
        "tables": proofs,
        "archived_fields": dict(fields),
        "archive": str(archive),
        "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "every_patch_inverse_verified": True,
        "completed_original_protocol_identity_outputs_preserved": historical_count,
        "historical_identity_proof": historical_path,
        "model_calls": 0,
        "company_api_calls": 0,
        "seconds": time.monotonic() - started,
    }
    receipt.write_text(json.dumps(result, indent=2) + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--decode", action="store_true")
    p.add_argument("--normalize-native", action="store_true")
    p.add_argument("--source", required=True)
    p.add_argument("--source-oid", type=int, required=True)
    p.add_argument("--target-runtime")
    p.add_argument("--target")
    p.add_argument("--target-oid", type=int)
    p.add_argument("--tenant")
    p.add_argument("--legacy-runtime")
    p.add_argument("--legacy-python")
    p.add_argument("--receipt")
    p.add_argument("--historical-identity-receipt")
    args = p.parse_args()
    if args.decode:
        decode(args)
    elif args.normalize_native:
        assert args.target and args.target_oid and args.tenant and args.receipt
        normalize_native_storage(args)
    else:
        assert all(
            getattr(args, k)
            for k in (
                "target",
                "target_oid",
                "tenant",
                "legacy_runtime",
                "legacy_python",
                "receipt",
            )
        )
        upgrade(args)


if __name__ == "__main__":
    main()
