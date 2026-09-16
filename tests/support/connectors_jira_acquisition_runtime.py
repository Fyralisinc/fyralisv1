"""Shared scenario builders; contains no test cases."""

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from pydantic import SecretStr

from fyralis.connectors.jira import (
    JiraAcquisitionLimitsV1,
    JiraAuthModeV1,
    JiraClientV1,
    JiraInstallationConfigV1,
    JiraRuntimeCredentialV1,
    JiraSecretReferenceV1,
)

FIXTURES = (
    (
        Path(__file__).resolve().parents[2] / "tests/connectors/test_jira_acquisition_runtime.py"
    ).parent
    / "fixtures"
    / "jira"
    / "acquisition_v1"
)


class MockState:
    def __init__(self, responses: list[tuple[int, dict[str, str], bytes]]) -> None:
        self.responses = responses
        self.requests: list[dict[str, Any]] = []


@contextmanager
def mock_jira(
    responses: list[tuple[int, dict[str, str], bytes]],
) -> Iterator[tuple[str, MockState]]:
    state = MockState(responses)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            state.requests.append(
                {
                    "method": "GET",
                    "path": self.path,
                    "authorization": self.headers.get("Authorization"),
                }
            )
            status, headers, body = state.responses.pop(0)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def config(base_url: str, **changes: object) -> JiraInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "jira:synthetic",
        "connector_installation_id": "installation-synthetic",
        "installation_generation": 7,
        "enabled": True,
        "base_url": base_url,
        "account_email": "robot@example.invalid",
        "auth_mode": JiraAuthModeV1.BASIC_API_TOKEN,
        "credential_reference": JiraSecretReferenceV1(
            secret_name="jira-synthetic", secret_key="api-token"
        ),
        "allowed_project_ids": frozenset({"10001"}),
        "limits": JiraAcquisitionLimitsV1(),
    }
    values.update(changes)
    return JiraInstallationConfigV1.model_validate(values, strict=True)


def credential() -> JiraRuntimeCredentialV1:
    return JiraRuntimeCredentialV1(secret=SecretStr("synthetic-api-token"))


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def client(
    configuration: JiraInstallationConfigV1, sleeps: list[float] | None = None
) -> JiraClientV1:
    return JiraClientV1(
        configuration,
        credential(),
        sleep=(sleeps.append if sleeps is not None else lambda _: None),
    )
