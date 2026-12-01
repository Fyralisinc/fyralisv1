"""Retirement refusal preserves exact identity/backends without disconnecting anyone."""

import json
from datetime import UTC, datetime

import pytest

from scripts import qualify_learning_saved_flow as harness


class Admin:
    def __init__(self, oid):
        self.oid = oid
        self.exists = True
        self.clients = []
        self.queries = []
        self.dropped = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def execute(self, query, params=None):
        query = query if isinstance(query, str) else query.as_string()
        self.queries.append((query, params))
        if "SELECT oid FROM pg_database" in query:
            self.one = (self.oid,) if self.exists else None
        elif "FROM pg_stat_activity" in query:
            self.many = self.clients
        elif query.startswith("DROP DATABASE "):
            assert not self.clients
            self.dropped = True
            self.exists = False
        elif "SELECT 1 FROM pg_database" in query:
            self.one = (1,) if self.exists else None
        else:
            pytest.fail("Unexpected retirement SQL: " + query)
        return self

    def fetchone(self):
        return self.one

    def fetchall(self):
        return self.many


def setup(tmp_path, monkeypatch):
    metadata = {"database": "fyralis_learning_gate_" + "a" * 16, "oid": 713}
    for name, value in {
        "runtime-manifest.json": {"files": {}},
        "canonical.json": {"passed": True},
        "cold-replay.json": {"passed": True},
        "custody.json": {"saved": "immutable test custody"},
        "database.json": metadata,
    }.items():
        (tmp_path / name).write_text(json.dumps(value))
    admin = Admin(metadata["oid"])
    monkeypatch.setattr(harness.psycopg, "connect", lambda **_: admin)
    return metadata, admin


def test_active_backend_snapshot_survives_rejection_and_explicit_retirement(tmp_path, monkeypatch):
    metadata, admin = setup(tmp_path, monkeypatch)
    instant = datetime.now(UTC)
    admin.clients = [
        (
            82,
            "client backend",
            "qa-owned-client",
            "idle",
            "Client",
            "ClientRead",
            instant,
            None,
            instant,
            instant,
        )
    ]
    with pytest.raises(AssertionError, match="retirement blocked"):
        harness.retire(tmp_path)
    (receipt,) = tmp_path.glob("retirement-blocked-*.json")
    before = receipt.read_bytes()
    diagnostic = json.loads(before)
    assert diagnostic["reason"] == "database_has_backends"
    assert diagnostic["database"] == metadata["database"]
    assert diagnostic["expected_oid"] == metadata["oid"]
    assert diagnostic["backends"][0] == {
        "pid": 82,
        "backend_type": "client backend",
        "application_name": "qa-owned-client",
        "state": "idle",
        "wait_event_type": "Client",
        "wait_event": "ClientRead",
        "backend_start": str(instant),
        "xact_start": None,
        "query_start": str(instant),
        "database_now": str(instant),
    }
    assert not admin.dropped and not (tmp_path / "retired.json").exists()

    # Other backend types also block; do not assume that an unobserved old failure
    # was autovacuum or silently remove non-client backends from the guard.
    admin.clients = [
        (
            83,
            "autovacuum worker",
            "",
            "active",
            "IO",
            "DataFileRead",
            instant,
            instant,
            instant,
            instant,
        )
    ]
    with pytest.raises(AssertionError, match="retirement blocked"):
        harness.retire(tmp_path)
    assert len(list(tmp_path.glob("retirement-blocked-*.json"))) == 2
    assert receipt.read_bytes() == before
    assert not admin.dropped
    admin.clients = []
    harness.retire(tmp_path)
    assert not admin.exists and admin.dropped
    assert json.loads((tmp_path / "retired.json").read_text())["absent"]
    assert receipt.read_bytes() == before
    assert not any("terminate" in q or "FORCE" in q for q, _ in admin.queries)


def test_changed_oid_is_captured_before_backend_lookup_then_correct_identity_retires(
    tmp_path, monkeypatch
):
    metadata, admin = setup(tmp_path, monkeypatch)
    admin.oid += 1
    with pytest.raises(AssertionError, match="retirement blocked"):
        harness.retire(tmp_path)
    (receipt,) = tmp_path.glob("retirement-blocked-*.json")
    diagnostic = json.loads(receipt.read_text())
    assert diagnostic["reason"] == "database_identity_changed"
    assert diagnostic["expected_oid"] == metadata["oid"]
    assert diagnostic["observed_oid"] == admin.oid
    assert not any("pg_stat_activity" in q for q, _ in admin.queries)
    assert not admin.dropped
    admin.oid = metadata["oid"]
    harness.retire(tmp_path)
    assert json.loads((tmp_path / "retired.json").read_text())["absent"]
