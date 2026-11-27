"""Retained demo operator boundaries; no infrastructure or model calls."""

import importlib.util
import json
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest

PATH = Path(__file__).resolve().parents[2] / "deploy/local/erp-core/sap_b1_demo.py"
spec = importlib.util.spec_from_file_location("sap_demo", PATH)
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


class Admin:
    def __init__(self, *, oid=41, clients=0, cluster_clients=0):
        self.oid = oid
        self.clients = clients
        self.cluster_clients = cluster_clients
        self.dropped = False
        self.queries = []

    def execute(self, statement, parameters=None):
        query = str(statement)
        self.queries.append((query, parameters))
        if "DROP DATABASE" in query:
            self.dropped = True
            self.oid = None
            result = None
        elif "pg_database" in query:
            result = (self.oid,) if self.oid is not None else None
        elif "backend_type" in query:
            result = (self.cluster_clients,)
        else:
            result = (self.clients,)
        return SimpleNamespace(fetchone=lambda: result)


@pytest.mark.parametrize("oid,clients,cluster_clients", [(42, 0, 0), (41, 1, 0), (41, 0, 1)])
def test_retirement_refuses_changed_identity_or_active_clients(oid, clients, cluster_clients):
    admin = Admin(oid=oid, clients=clients, cluster_clients=cluster_clients)
    with pytest.raises(RuntimeError, match="retained"):
        demo.drop_owned_database(admin, "sap_b1_demo_fabricated", 41)
    assert not admin.dropped


def test_retirement_checks_identity_clients_then_drop_and_final_absence():
    admin = Admin()
    demo.drop_owned_database(admin, "sap_b1_demo_fabricated", 41)
    assert admin.dropped
    assert ["pg_database" in q for q, _ in admin.queries] == [True, False, False, False, True]
    assert "datid=%s" in admin.queries[1][0] and admin.queries[1][1] == (41,)
    assert "pid<>pg_backend_pid()" in admin.queries[2][0]


def test_retirement_refuses_nonowned_database_before_sql():
    admin = Admin()
    with pytest.raises(ValueError, match="owned"):
        demo.drop_owned_database(admin, "postgres", 41)
    assert not admin.queries


def test_operator_state_is_private_atomic_and_name_is_bounded(tmp_path, monkeypatch):
    monkeypatch.setattr(demo, "BASE", tmp_path)
    output = tmp_path / "private.json"
    demo.write_json(output, {"fabricated": "private"})
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert demo.load(output) == {"fabricated": "private"}
    assert not output.with_suffix(".json.tmp").exists()
    for name in ("../other", "a/b", "", "UPPER", "x" * 49):
        with pytest.raises(ValueError):
            demo.state_directory(name)
    (tmp_path / "linked").symlink_to(tmp_path)
    with pytest.raises(ValueError):
        demo.state_directory("linked")


def test_sql_wrapper_is_readonly_single_prepared_statement_and_bounded(monkeypatch):
    calls = []

    class Connection:
        read_only = False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def execute(self, statement, **kwargs):
            calls.append((statement, kwargs, self.read_only))
            return SimpleNamespace(
                description=[SimpleNamespace(name="evidence_id")],
                fetchmany=lambda limit: [[str(limit)]],
            )

    monkeypatch.setattr("psycopg.connect", lambda dsn: Connection())
    assert demo.inspect_sql({"inspection_dsn": "private"}, "SELECT evidence_id") == {
        "columns": ["evidence_id"],
        "rows": [["256"]],
    }
    assert calls == [
        ("SET LOCAL statement_timeout='10s'", {}, True),
        ("SET LOCAL fyralis.tenant_id='sap-demo-tenant'", {}, True),
        ("SELECT evidence_id", {"prepare": True}, True),
    ]
    assert "JOIN evidence.items" in demo.LINEAGE_SQL
    assert "raw_lineage" in demo.LINEAGE_SQL
    assert json.dumps(demo.SUMMARY_SQL).find("PENDING_GROUNDING") > 0


def test_count_acceptance_matches_named_boundaries_independent_of_sql_row_order():
    rows = [
        ["source_heads", 128],
        ["raw_capture_attempts", 16],
        ["durable_pending_grounding", 128],
        ["evidence_items", 128],
    ]
    assert demo.expected_counts({"rows": rows})
    assert not demo.expected_counts({"rows": rows[:-1]})
    rows[0][1] = 127
    assert not demo.expected_counts({"rows": rows})


def test_native_jsonb_custody_timestamp_roundtrip_keeps_exact_receipt():
    import hashlib

    from fyralis.connectors.runtime import (
        InMemoryRawBroker,
        InMemoryRawObjectStore,
        capture_raw_page_v3,
    )
    from tests.support.sap_b1_native import capture_command, installation

    raw = b'{"value":[]}'
    expected = capture_raw_page_v3(
        capture_command(installation(), "Items"),
        SimpleNamespace(
            installation_generation=1, raw_response=raw, raw_digest=hashlib.sha256(raw).hexdigest()
        ),
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
    )
    payload = json.loads(expected.model_dump_json())
    assert isinstance(payload["captured_at"], str)
    assert demo.custody_receipt_from_json(payload) == expected
