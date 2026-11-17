"""The managed document handoff uses only DB and current server-owned Notion scope."""

from types import SimpleNamespace

import psycopg
import pytest
import yaml

from fyralis.app import document_route_runtime_environment as module
from fyralis.app.commands import RuntimeRole
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.worker import ProbeKind
from fyralis.foundation import FrozenClock
from tests.app.test_local_role_entrypoint import _environment
from tests.app.test_notion_managed_g0_postgres import NOW


def test_document_routes_current_scope_database_readiness_and_empty_idle(monkeypatch):
    configuration = SimpleNamespace(tenant_id="tenant-current", slack_notion=object())
    selected = [None]
    state = [SourceConnectionStateV1.PAUSED]
    healthy = [True]
    external_ready = [True]
    events = []
    monkeypatch.setattr(module, "load_source_onboarding_runtime_config_v1", lambda p: configuration)

    class ConnectionFactory:
        def __init__(self, load, *, tenant_id, connect_timeout_seconds):
            assert tenant_id == "tenant-current"
            assert connect_timeout_seconds == 10
            self.load = load

        def check_ready(self):
            assert self.load() == "synthetic-private-dsn"
            if not healthy[0]:
                raise psycopg.OperationalError("synthetic unavailable")

    class Store:
        def __init__(self, connect, *, tenant_id):
            assert tenant_id == "tenant-current"

        def load(self, **identity):
            assert identity == dict(connector_installation_id="notion", installation_generation=7)
            return SimpleNamespace(snapshot=SimpleNamespace(state=state[0]))

    class Coordinator:
        def __init__(self, ledger, *, clock):
            pass

        def run_once(self, tenant, owner, *, limit, source_instance_id):
            events.append((tenant, owner, limit, source_instance_id))
            return ()

    monkeypatch.setattr(module, "PostgresConnectionFactoryV1", ConnectionFactory)
    monkeypatch.setattr(module, "PostgresSourceConnectionStoreV1", Store)
    monkeypatch.setattr(module, "EvidenceLedger", lambda *a, **kw: object())
    monkeypatch.setattr(module, "DocumentRouteCoordinator", Coordinator)
    monkeypatch.setattr(
        module, "load_current_notion_configuration_v1", lambda *a, **kw: selected[0]
    )
    environment = {
        **_environment(RuntimeRole.EVIDENCE_COORDINATOR),
        "FYRALIS_DATABASE_URL": "synthetic-private-dsn",
        "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/protected/onboarding.json",
        "FYRALIS_DOCUMENT_ROUTES_OWNER_ID": "pod-owned",
    }
    process = module.compose_environment_document_routes_role_process(
        environment,
        clock=FrozenClock(NOW),
        shutdown_requested=lambda: False,
        idle_wait=lambda: None,
        readiness=lambda: external_ready[0],
    )
    assert process.probe(ProbeKind.READY).ok
    healthy[0] = False
    assert not process.probe(ProbeKind.READY).ok
    healthy[0] = True
    external_ready[0] = False
    assert not process.probe(ProbeKind.READY).ok
    external_ready[0] = True
    assert process.probe(ProbeKind.READY).ok
    assert process.runtime.process_one() is None
    selected[0] = SimpleNamespace(
        connector_installation_id="notion",
        installation_generation=7,
        source_instance_id="notion:current",
    )
    assert process.runtime.process_one() is None
    assert events == []
    state[0] = SourceConnectionStateV1.HEALTHY
    assert process.runtime.process_one() is None
    assert events == [("tenant-current", "pod-owned", 10, "notion:current")]
    selected[0] = None
    assert process.runtime.process_one() is None
    assert len(events) == 1


def test_disabled_document_routes_needs_no_database_or_source_configuration():
    process = module.compose_environment_document_routes_role_process(
        _environment(RuntimeRole.EVIDENCE_COORDINATOR, enabled=False),
        clock=FrozenClock(NOW),
        shutdown_requested=lambda: False,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    assert process.runtime is None


@pytest.mark.parametrize("gate", ["FYRALIS_THINK_ENABLED", "FYRALIS_ROUTE_RELEASE_ENABLED"])
def test_document_routes_rejects_model_release_gates_before_dependencies(gate):
    with pytest.raises(ValueError, match="disabled"):
        module.compose_environment_document_routes_role_process(
            {**_environment(RuntimeRole.EVIDENCE_COORDINATOR), gate: "true"},
            clock=FrozenClock(NOW),
            shutdown_requested=lambda: False,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )


def test_local_document_workers_have_exact_separate_credentials_and_state():
    from pathlib import Path

    path = Path(__file__).parents[2] / "deploy/local/collaboration/workloads.yaml"
    documents = {item["metadata"]["name"]: item for item in yaml.safe_load_all(path.read_text())}
    for name, mode, secret in (
        ("collaboration-notion-aggregate", "notion", "notion-aggregate-runtime"),
        ("collaboration-document-routes", "document-routes", "document-routes-runtime"),
    ):
        pod = documents[name]["spec"]["template"]["spec"]
        container = pod["containers"][0]
        assert pod["automountServiceAccountToken"] is False
        assert container["args"] == [mode]
        env = {value["name"]: value for value in container["env"]}
        assert env["FYRALIS_THINK_ENABLED"]["value"] == "false"
        assert env["FYRALIS_ROUTE_RELEASE_ENABLED"]["value"] == "false"
        assert env["FYRALIS_DATABASE_URL"]["valueFrom"]["secretKeyRef"]["name"] == secret
        assert not any("token" in mount["name"] for mount in container["volumeMounts"])
        assert container["readinessProbe"]["httpGet"]["port"] == 8799
        if mode == "document-routes":
            assert "envFrom" not in container and "initContainers" not in pod
            assert {mount["name"] for mount in container["volumeMounts"]} == {"config", "state"}
            assert all(mount["readOnly"] for mount in container["volumeMounts"])
        else:
            assert container["envFrom"] == [{"secretRef": {"name": "transport-runtime"}}]
            assert pod["initContainers"][0]["name"] == "kafka-proxy"
