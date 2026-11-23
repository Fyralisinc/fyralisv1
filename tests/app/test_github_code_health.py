"""Native code probes reuse the running process's dependencies and model."""

from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

from fyralis.app.github_code_health import start_github_code_health


def test_running_code_health_distinguishes_dependencies_shutdown_and_safe_errors():
    state = {"ready": True, "alive": True}
    calls = []

    def ready():
        calls.append(True)
        if state["ready"] == "fault":
            raise RuntimeError("private credential fixture must not appear")
        return bool(state["ready"])

    server = start_github_code_health(ready, alive=lambda: state["alive"], address=("127.0.0.1", 0))

    def get(path):
        try:
            with urlopen(f"http://127.0.0.1:{server.server_port}{path}", timeout=2) as response:
                return response.status, response.read()
        except HTTPError as error:
            return error.code, error.read()

    try:
        assert get("/live") == (200, b"ready\n") and not calls
        assert get("/ready") == (200, b"ready\n")
        state["ready"] = False
        assert get("/ready") == (503, b"not ready\n")
        assert get("/live") == (200, b"ready\n")
        state["ready"] = "fault"
        assert get("/ready") == (503, b"not ready\n")
        state["alive"] = False
        assert get("/live") == (503, b"not ready\n")
        assert get("/unknown")[0] == 404
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("thread_profile,probe", [("2", True), ("4", False)])
def test_native_cloud_connection_forces_hostname_verified_tls_even_if_dsn_disables_it(
    tmp_path, monkeypatch, thread_profile, probe
):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from fyralis.app import github_code_runtime as runtime
    from fyralis.app.source_onboarding_credential_custody import KubernetesSecretTargetV1
    from fyralis.foundation import SystemClock

    ca = tmp_path / "ca.pem"
    ca.write_text("public trust fixture; no live TLS qualification")
    policy = SimpleNamespace(
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
    )
    config = SimpleNamespace(
        policy=policy,
        private_key_mount_root=tmp_path,
        private_key_target=lambda: KubernetesSecretTargetV1("test", "app", "key"),
    )
    monkeypatch.setattr(
        runtime,
        "load_source_onboarding_runtime_config_v1",
        lambda _path: SimpleNamespace(github=config),
    )
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.info.transaction_status.name = "IDLE"
    connection.execute.return_value.fetchone.return_value = (1,)
    connect = MagicMock(return_value=connection)
    monkeypatch.setattr(runtime.psycopg, "connect", connect)
    monkeypatch.setattr(runtime, "S3RawObjectStore", lambda _c: MagicMock())
    monkeypatch.setattr(runtime, "S3CodeObjectStore", lambda _c: MagicMock())
    model = MagicMock()
    monkeypatch.setattr(runtime, "PinnedJinaCodeEmbedderV1", model)
    env = {
        "FYRALIS_ROLE": "code-index",
        "FYRALIS_RELEASE_VERSION": "0.1.0",
        "FYRALIS_ROLE_ENABLED": "true",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "true",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "4",
        "FYRALIS_RAW_S3_BUCKET": "fixture-raw",
        "FYRALIS_RAW_S3_REGION": "us-east-1",
        "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
        "FYRALIS_CODE_S3_BUCKET": "fixture-code",
        "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/config.json",
        "FYRALIS_DATABASE_URL": "postgresql://fixture.invalid/db?sslmode=disable",
        "FYRALIS_DATABASE_TLS_ROOT_CERT": str(ca),
        "FYRALIS_CODE_EMBEDDING_MODEL_ROOT": str(tmp_path),
        "FYRALIS_CODE_INFERENCE_THREADS": thread_profile,
    }
    process = runtime.compose_github_code_role_process(
        env,
        clock=SystemClock(),
        shutdown_requested=lambda: False,
        idle_wait=lambda: None,
        readiness=lambda: True,
        readiness_probe=probe,
    )
    try:
        assert process.runtime.readiness()
        assert connect.call_args.kwargs == {
            "connect_timeout": 10,
            "sslmode": "verify-full",
            "sslrootcert": str(ca),
        }
        if probe:
            model.assert_not_called()
        else:
            model.assert_called_once_with(tmp_path, intra_op_threads=4)
    finally:
        process.close()
