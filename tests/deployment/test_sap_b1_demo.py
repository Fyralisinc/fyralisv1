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


def test_cold_private_runtime_carries_native_s3_authentication(tmp_path):
    import os
    import subprocess
    import sys

    aws = {
        "AWS_ACCESS_KEY_ID": "fabricated-access",
        "AWS_SECRET_ACCESS_KEY": "fabricated-secret",
        "AWS_DEFAULT_REGION": "us-east-1",
        "AWS_EC2_METADATA_DISABLED": "true",
        "AWS_CA_BUNDLE": "/fabricated/ca.pem",
    }
    environment = demo.sync_runtime_environment(
        {
            **aws,
            "FYRALIS_ERP_RAW_BUCKET": "fabricated",
            "PGSSLMODE": "verify-full",
            "UNRELATED": "omit",
        }
    )
    assert "UNRELATED" not in environment
    bundle = tmp_path / "runtime-environment.json"
    demo.write_json(bundle, environment)
    assert stat.S_IMODE(bundle.stat().st_mode) == 0o600
    script = (
        "import json,os,sys;"
        "b=json.load(open(sys.argv[1]));os.environ.update(b);"
        "assert all(os.environ[k]==v for k,v in b.items());"
        "assert os.environ['FYRALIS_THINK_ENABLED']=='false';"
        "assert os.environ['FYRALIS_ROUTE_RELEASE_ENABLED']=='false';"
        "print('cold-native-environment-complete')"
    )
    child = subprocess.run(
        [sys.executable, "-c", script, str(bundle)],
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert child.returncode == 0 and child.stdout.strip() == "cold-native-environment-complete"
    assert environment.items() >= aws.items()


def test_foreground_failure_replaces_stale_success_and_explicit_rerun_completes(
    tmp_path, monkeypatch, capsys
):
    import sys
    from contextlib import nullcontext

    from fyralis.app.sap_b1_sync import SapB1SyncCycleResultV1

    root = tmp_path / "fixture"
    root.mkdir()
    monkeypatch.setattr(demo, "BASE", tmp_path)
    demo.write_json(root / "status.json", {"state": "ready"})
    demo.write_json(root / "private.json", {"database_dsn": "never-connected"})
    demo.write_json(
        root / "runtime-environment.json",
        {
            "FYRALIS_THINK_ENABLED": "false",
            "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
            "FYRALIS_ERP_TLS_CA": "/fabricated/ca.pem",
        },
    )
    demo.write_json(root / "sync-proof.json", {"state": "cycle_complete", "cycles": 99})
    installation = SimpleNamespace(tenant_id="tenant", source_instance_id="source")
    monkeypatch.setattr(
        demo, "demo_bindings", lambda _: (installation, {("tenant", "source"): (object(),)})
    )
    monkeypatch.setattr(demo, "native_pipeline", lambda *args, **kwargs: nullcontext(object()))
    monkeypatch.setattr(
        "fyralis.connectors.runtime.S3RawObjectStore", lambda _: nullcontext(object())
    )
    monkeypatch.setattr(
        "fyralis.connectors.runtime.KafkaConfirmedPublisher",
        lambda _: SimpleNamespace(close=lambda: None),
    )
    monkeypatch.setattr("fyralis.connectors.runtime.PostgresAcquisitionState", lambda _: object())
    monkeypatch.setattr(
        "fyralis.connectors.sap_b1.acquisition.SapB1CloudExecutorV1", lambda **kwargs: object()
    )
    monkeypatch.setattr("tests.support.erp_synthetic.kafka_config", lambda: object())
    monkeypatch.setattr("tests.support.erp_synthetic.s3_config", lambda: object())
    monkeypatch.setattr("ssl.create_default_context", lambda **kwargs: None)
    failed = True

    class Runner:
        def __init__(self, **kwargs):
            pass

        def run_cycle(self):
            if failed:
                raise RuntimeError("private provider response must not escape")
            return SapB1SyncCycleResultV1(1, ("Items",), False)

    monkeypatch.setattr("fyralis.app.source_gateway_runtime.compose_sap_b1_source_sync", Runner)
    monkeypatch.setattr(sys, "argv", [str(PATH), "sync", "--name", "fixture", "--cycles", "1"])
    assert demo.main() == 1
    output = json.loads(capsys.readouterr().out)
    assert output["state"] == "action_required" and output["error_type"] == "RuntimeError"
    assert "explicitly rerun" in output["next_action"]
    assert "private provider response" not in json.dumps(output)
    assert demo.load(root / "sync-proof.json")["state"] == "action_required"
    assert stat.S_IMODE((root / "sync.lock").stat().st_mode) == 0o600
    failed = False
    assert demo.main() == 0
    assert json.loads(capsys.readouterr().out)["state"] == "complete"
    assert demo.load(root / "sync-proof.json")["state"] == "cycle_complete"


def test_rejected_concurrent_sync_preserves_active_owner_receipt(tmp_path, monkeypatch):
    import fcntl

    root = tmp_path / "fixture"
    root.mkdir()
    demo.write_json(
        root / "runtime-environment.json",
        {
            "FYRALIS_THINK_ENABLED": "false",
            "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        },
    )
    demo.write_json(root / "private.json", {"database_dsn": "never-connected"})
    owner = {"state": "cycle_complete", "cycles": 7}
    demo.write_json(root / "sync-proof.json", owner)
    installation = SimpleNamespace(tenant_id="tenant", source_instance_id="source")
    monkeypatch.setattr(demo, "demo_bindings", lambda _: (installation, {("tenant", "source"): ()}))
    with (root / "sync.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = demo.run_sync(root, cycles=1)
    assert result["state"] == "action_required"
    assert demo.load(root / "sync-proof.json") == owner
