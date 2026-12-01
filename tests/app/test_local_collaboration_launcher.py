"""Gate the local launcher boundary used by the actual Kubernetes workloads."""

from types import SimpleNamespace

import pytest

from fyralis.app.commands import RuntimeRole
from fyralis.app.worker import ProbeKind
from scripts import run_local_collaboration_role as launcher


@pytest.mark.parametrize(
    "mode,role",
    [
        ("poll", RuntimeRole.POLL_BACKFILL),
        ("raw", RuntimeRole.RAW_NORMALIZER),
        ("evidence", RuntimeRole.EVIDENCE_COORDINATOR),
        ("notion", RuntimeRole.EVIDENCE_COORDINATOR),
        ("document-routes", RuntimeRole.EVIDENCE_COORDINATOR),
        ("document-projection", RuntimeRole.EVIDENCE_COORDINATOR),
        ("prethink", RuntimeRole.IDENTITY_REPAIR_REDRIVE),
        ("webhook", RuntimeRole.WEBHOOK_API),
    ],
)
def test_native_role_health_shutdown_and_think_fence(monkeypatch, mode, role):
    observed = []
    unhealthy = False
    lifecycle = None

    def compose(selected, environment, *, lifecycle: object):
        assert selected is role
        assert environment["FYRALIS_THINK_ENABLED"] == "false"
        assert environment["FYRALIS_ROUTE_RELEASE_ENABLED"] == "false"
        if mode in {"notion", "document-routes", "document-projection"}:
            assert environment["FYRALIS_TENANT_ID"] == "tenant-from-config"
            assert environment["FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD"] == (
                "notion-aggregate" if mode == "notion" else mode
            )
        observed.append(lifecycle)

        def probe(kind):
            assert kind is ProbeKind.READY
            return SimpleNamespace(ok=not unhealthy)

        return SimpleNamespace(
            probe=probe,
            run=lambda: observed.append("run"),
            close=lambda: observed.append("closed"),
        )

    def health_server(ready):
        nonlocal unhealthy, lifecycle
        lifecycle = observed[0]
        assert ready() is True
        unhealthy = True
        assert ready() is False
        unhealthy = False
        lifecycle.request_shutdown()
        assert ready() is False
        return SimpleNamespace(shutdown=lambda: None, server_close=lambda: None)

    monkeypatch.setattr(
        launcher,
        "load_source_onboarding_runtime_config_v1",
        lambda path: SimpleNamespace(tenant_id="tenant-from-config"),
    )
    monkeypatch.setenv("FYRALIS_SOURCE_ONBOARDING_CONFIG", "/config/onboarding.json")
    monkeypatch.setenv("FYRALIS_TENANT_ID", "untrusted-inherited-tenant")
    monkeypatch.setenv(
        "FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD",
        "notion-aggregate" if mode == "document-projection" else "document-projection",
    )
    monkeypatch.setattr(launcher.sys, "argv", ["launcher", mode])
    monkeypatch.setenv("FYRALIS_THINK_ENABLED", "true")
    monkeypatch.setenv("FYRALIS_ROUTE_RELEASE_ENABLED", "true")
    monkeypatch.setattr(launcher, "compose_local_role_process", compose)
    monkeypatch.setattr(launcher, "start_code_readiness_server", health_server)
    launcher.main()
    assert observed[1:] == ["run", "closed"]
