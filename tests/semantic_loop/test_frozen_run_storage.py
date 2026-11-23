"""Shared history must preserve exact frozen views and native recovery semantics."""

import copy
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, PrincipalId, RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticRunConflict,
    SemanticRunLeaseLost,
    SemanticRunRequest,
)
from fyralis.semantic_loop.frozen_run_storage import pack_run_snapshot, unpack_run_snapshot
from fyralis.semantic_loop.journal import SemanticRunLease
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateRecord,
    ObjectLocalStateSnapshot,
    ObjectLocalStateTarget,
)


def test_shared_blocks_are_exact_scoped_and_recoverable(connection_factory):
    entry = {"statement": "Build compatibility remains uncertain.\n日本語" * 400, "id": "entry-1"}
    raw = {
        "access_scope_digest": "a" * 64,
        "targets": [{"object_id": "engineer", "current": {"active_entries": [entry]}}],
        "discovered_entries": [{"entry": entry, "is_current": False}],
        "context_objects": [],
        # Unknown opaque data and explicit empty/omitted fields must survive unchanged.
        "opaque": {"_run_entry_block": 42, "optional": None},
    }
    original = copy.deepcopy(raw)
    with connection_factory() as c, c.cursor(row_factory=dict_row) as cur:
        packed = pack_run_snapshot(cur, "tenant-a", raw)
        count = c.execute("SELECT count(*) FROM semantic_runs.frozen_run_blocks").fetchone()[0]
        for _ in range(5):
            assert pack_run_snapshot(cur, "tenant-a", raw) == packed
        assert (
            c.execute("SELECT count(*) FROM semantic_runs.frozen_run_blocks").fetchone()[0] == count
        )
        assert raw == original  # Packing must not mutate the caller's JSON.
        assert len(json.dumps(packed)) < len(json.dumps(raw)) // 20
    # A fresh process/connection needs only immutable blocks, never current State heads.
    with connection_factory() as c, c.cursor(row_factory=dict_row) as cur:
        assert unpack_run_snapshot(cur, "tenant-a", packed) == original
        assert unpack_run_snapshot(cur, "tenant-a", {"targets": []}) == {"targets": []}
        with pytest.raises(ValueError, match="another tenant"):
            unpack_run_snapshot(cur, "tenant-b", packed)
        borrowed = {**packed, "tenant_id": "tenant-b"}
        with pytest.raises(ValueError, match="missing or changed"):
            unpack_run_snapshot(cur, "tenant-b", borrowed)
        other = pack_run_snapshot(cur, "tenant-b", raw)
        assert unpack_run_snapshot(cur, "tenant-b", other) == original
        assert other["snapshot"]["targets"] != packed["snapshot"]["targets"]
        block = cur.execute(
            "SELECT * FROM semantic_runs.frozen_run_blocks WHERE tenant_id='tenant-a' LIMIT 1"
        ).fetchone()
        cur.execute(
            "UPDATE semantic_runs.frozen_run_blocks SET payload=%s "
            "WHERE tenant_id=%s AND block_id=%s",
            (Jsonb({"changed": True}), "tenant-a", block["block_id"]),
        )
        with pytest.raises(ValueError, match="missing or changed"):
            unpack_run_snapshot(cur, "tenant-a", packed)
        # Explicit correction restores the exact immutable payload; no replacement head.
        cur.execute(
            "UPDATE semantic_runs.frozen_run_blocks SET payload=%s "
            "WHERE tenant_id=%s AND block_id=%s",
            (Jsonb(block["payload"]), "tenant-a", block["block_id"]),
        )
        assert unpack_run_snapshot(cur, "tenant-a", packed) == original
        cur.execute(
            "DELETE FROM semantic_runs.frozen_run_blocks WHERE tenant_id=%s AND block_id=%s",
            ("tenant-a", block["block_id"]),
        )
        with pytest.raises(ValueError, match="missing or changed"):
            unpack_run_snapshot(cur, "tenant-a", packed)
        cur.execute(
            "INSERT INTO semantic_runs.frozen_run_blocks(tenant_id,block_id,digest,payload) "
            "OVERRIDING SYSTEM VALUE VALUES (%s,%s,%s,%s)",
            ("tenant-a", block["block_id"], block["digest"], Jsonb(block["payload"])),
        )
        assert unpack_run_snapshot(cur, "tenant-a", packed) == original
        tampered = copy.deepcopy(packed)
        tampered["snapshot"]["opaque"]["optional"] = "changed"
        with pytest.raises(ValueError, match="checksum"):
            unpack_run_snapshot(cur, "tenant-a", tampered)
    with (
        pytest.raises(RuntimeError, match="interrupted"),
        connection_factory() as c,
        c.cursor(row_factory=dict_row) as cur,
    ):
        pack_run_snapshot(cur, "tenant-rollback", raw)
        raise RuntimeError("interrupted before publication")
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.frozen_run_blocks WHERE tenant_id='tenant-rollback'"
        ).fetchone() == (0,)


def test_native_journal_packs_restarts_and_preserves_lease_and_conflict_guards(
    connection_factory, tenant, instant
):
    viewer = PrincipalContext(
        tenant_id=tenant, principal_id=PrincipalId("reader"), policy_version=1
    )
    context = PostgresRetrieval(connection_factory).bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER, scope_id=RunId("frozen-native"), question="Status?"
        ),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        principal=viewer,
        semantic_run_id=context.snapshot.scope_id,
        mode=RunMode.QUESTION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
        context=context,
    )
    frozen = ObjectLocalStateSnapshot(
        access_scope_digest=context.snapshot.access_scope_digest,
        targets=(
            ObjectLocalStateTarget(
                object_id=ObjectId("atlas"),
                object_version=1,
                current=ObjectLocalStateRecord(
                    object_id=ObjectId("atlas"),
                    object_version=1,
                    state_version=1,
                    summary="The original frozen statement.\n",
                    supporting_evidence_ids=(EvidenceId("e-1"),),
                    effect_digest="a" * 64,
                    created_at=instant,
                ),
            ),
        ),
    )
    journal = PostgresRunJournal(connection_factory)
    journal.begin_or_load(request)
    with journal.claim(request) as lease:
        with pytest.raises(SemanticRunLeaseLost):
            journal.record_object_state_context(
                request, SemanticRunLease(owner="wrong", generation=1), frozen
            )
        journal.record_object_state_context(request, lease, frozen)
        journal.record_object_state_context(request, lease, frozen)
        with pytest.raises(SemanticRunConflict, match="context changed"):
            journal.record_object_state_context(
                request,
                lease,
                ObjectLocalStateSnapshot(
                    access_scope_digest=context.snapshot.access_scope_digest,
                ),
            )
    restored = PostgresRunJournal(connection_factory).begin_or_load(request)
    assert restored.object_state_context == frozen
    assert (restored.semantic_calls, restored.search_count, restored.repair_count) == (0, 0, 0)
    with connection_factory() as c:
        payload = c.execute("SELECT object_state_context FROM semantic_runs.runs").fetchone()[0]
        assert payload["storage_format"] == "shared-state-snapshot-v1"
        # Pre-migration history remains readable until explicit, lossless backfill.
        c.execute(
            "UPDATE semantic_runs.runs SET object_state_context=%s",
            (Jsonb(frozen.model_dump(mode="json", exclude_unset=True)),),
        )
    assert (
        PostgresRunJournal(connection_factory).begin_or_load(request).object_state_context == frozen
    )


def test_concurrent_snapshot_writers_share_blocks_in_one_lock_order(connection_factory):
    # Intake and Goal maintenance freeze overlapping State concurrently, in different orders.
    barrier = Barrier(2)
    first = {
        "targets": [
            {
                "current": {
                    "active_entries": [
                        {"statement": "Compatibility question", "id": "a"},
                        {"statement": "Capacity question", "id": "b"},
                    ]
                }
            }
        ]
    }
    second = copy.deepcopy(first)
    second["targets"][0]["current"]["active_entries"].reverse()

    class ConcurrentCursor:
        def __init__(self, cursor):
            self.cursor = cursor
            self.first_read = True

        def execute(self, *args):
            return self.cursor.execute(*args)

        def fetchall(self):
            rows = self.cursor.fetchall()
            if self.first_read:
                self.first_read = False
                barrier.wait(timeout=10)
            return rows

        def executemany(self, query, values):
            # Assert the gate even if OS scheduling happens not to produce a deadlock.
            assert [v[1] for v in values] == sorted(v[1] for v in values)
            return self.cursor.executemany(query, values)

    def freeze(raw):
        with connection_factory() as c, c.cursor(row_factory=dict_row) as cursor:
            c.execute("SET LOCAL lock_timeout='10s'")
            return pack_run_snapshot(ConcurrentCursor(cursor), "tenant-concurrent", raw)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(freeze, raw) for raw in (first, second)]
        packed = [future.result(timeout=20) for future in futures]
    with connection_factory() as c, c.cursor(row_factory=dict_row) as cursor:
        assert [unpack_run_snapshot(cursor, "tenant-concurrent", p) for p in packed] == [
            first,
            second,
        ]
        # Two immutable entries plus two differently ordered target blocks.
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.frozen_run_blocks WHERE tenant_id=%s",
            ("tenant-concurrent",),
        ).fetchone() == (4,)
