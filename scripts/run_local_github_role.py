"""Local qualification launcher for the existing native GitHub production role compositions."""

from __future__ import annotations

import os
import select
import signal
import socket
import socketserver
import sys
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import psycopg

from fyralis import __version__
from fyralis.app.commands import ROLE_SPECS, RuntimeRole
from fyralis.app.github_code_runtime import compose_github_code_role_process
from fyralis.app.github_ingestion_capability import github_v3_ingestion_capability
from fyralis.app.github_installation_authority import PostgresGitHubInstallationAuthorityStore
from fyralis.app.github_prethink import compose_github_prethink_role_process
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.ingestion_runtime import (
    EvidenceCoordinatorRuntimeConfigV1,
    compose_concrete_evidence_coordinator_role_process,
)
from fyralis.app.source_poll_runtime_environment import (
    _kafka_configuration,
    _object_configuration,
    compose_environment_source_poll_role_process,
)
from fyralis.app.source_raw_normalizer_runtime_environment import (
    compose_environment_source_raw_normalizer_role_process,
)
from fyralis.app.source_webhook_runtime_environment import (
    compose_environment_source_webhook_role_process,
)
from fyralis.app.worker import ProbeKind
from fyralis.connectors.runtime import KafkaConfirmedPublisher, S3RawObjectStore
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import SystemClock
from fyralis.ingestion import IngestionCoordinator, ProducerVersionsV1

READY_FILE = Path("/tmp/fyralis-role-ready")


def role_readiness(stopped: threading.Event, path: Path) -> Callable[[], bool]:
    """Advertise that composition succeeded and the managed worker entered its loop."""
    announced = False

    def ready() -> bool:
        nonlocal announced
        if stopped.is_set():
            return False
        if not announced:
            path.touch()
            announced = True
        return True

    return ready


def start_code_readiness_server(
    ready: Callable[[], bool], address: tuple[str, int] = ("0.0.0.0", 8799)
) -> HTTPServer:
    """Probe the running native process, with no fresh CLI import or cached ready file."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path != "/ready":
                self.send_error(404)
                return
            try:
                healthy = ready()
            except Exception:
                healthy = False
            body = b"ready\n" if healthy else b"not ready\n"
            self.send_response(200 if healthy else 503)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = HTTPServer(address, Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main() -> None:
    mode = sys.argv[1]
    env = dict(os.environ)
    if mode == "kafka-proxy":

        class Proxy(socketserver.BaseRequestHandler):
            def handle(self) -> None:
                with socket.create_connection(
                    (env["LOCAL_KAFKA_IP"], 19092), timeout=10
                ) as upstream:
                    while True:
                        ready, _, _ = select.select([self.request, upstream], [], [], 30)
                        for source in ready:
                            data = source.recv(65536)
                            if not data:
                                return
                            (upstream if source is self.request else self.request).sendall(data)

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        proxy_stopped = threading.Event()
        signal.signal(signal.SIGTERM, lambda *_: proxy_stopped.set())
        signal.signal(signal.SIGINT, lambda *_: proxy_stopped.set())
        with Server(("127.0.0.1", 19092), Proxy) as server:
            server.timeout = 0.5
            while not proxy_stopped.is_set():
                server.handle_request()
        return
    clock = SystemClock()
    stopped = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopped.set())
    signal.signal(signal.SIGINT, lambda *_: stopped.set())
    if mode == "preflight":
        with psycopg.connect(env["FYRALIS_DATABASE_URL"]) as connection:
            assert connection.execute("SELECT 1").fetchone() == (1,)
        objects = S3RawObjectStore(_object_configuration(env))
        publisher = KafkaConfirmedPublisher(_kafka_configuration(env))
        try:
            objects.check_ready()
            publisher.check_ready(
                topics=(
                    "fyralis.v1.raw.github",
                    "fyralis.v1.normalized.github",
                    "fyralis.v1.control.github",
                    "fyralis.v1.dlq.github",
                )
            )
        finally:
            objects.close()
            publisher.close()
        print("GitHub transport/database preflight: PASS; no provider calls")
        return
    role = {
        "poll": RuntimeRole.POLL_BACKFILL,
        "raw": RuntimeRole.RAW_NORMALIZER,
        "evidence": RuntimeRole.EVIDENCE_COORDINATOR,
        "webhook": RuntimeRole.WEBHOOK_API,
        "prethink": RuntimeRole.IDENTITY_REPAIR_REDRIVE,
        "code": RuntimeRole.CODE_INDEX,
    }[mode]
    READY_FILE.unlink(missing_ok=True)
    ready = (
        (lambda: not stopped.is_set()) if mode == "code" else role_readiness(stopped, READY_FILE)
    )
    env.update(
        FYRALIS_ROLE=role.value,
        FYRALIS_RELEASE_VERSION=__version__,
        FYRALIS_ROLE_ENABLED="true",
        FYRALIS_SOURCE_INTAKE_ENABLED="true",
        FYRALIS_ROUTE_RELEASE_ENABLED="false",
        FYRALIS_THINK_ENABLED="false",
        FYRALIS_DATABASE_CONNECTIONS_PER_POD=str(ROLE_SPECS[role].database_connections_per_pod),
    )

    def idle() -> None:
        stopped.wait(5 if mode in {"prethink", "code"} else 0.2)

    if mode == "code":
        process = compose_github_code_role_process(
            env,
            clock=clock,
            idle_wait=idle,
            shutdown_requested=stopped.is_set,
            readiness=ready,
        )
    elif mode == "prethink":
        process = compose_github_prethink_role_process(
            env,
            clock=clock,
            idle_wait=idle,
            shutdown_requested=stopped.is_set,
            readiness=ready,
        )
    elif mode == "poll":
        process = compose_environment_source_poll_role_process(
            env,
            clock=clock,
            idle_wait=idle,
            shutdown_requested=stopped.is_set,
            readiness=ready,
        )
    elif mode == "raw":
        process = compose_environment_source_raw_normalizer_role_process(
            env,
            now=clock.now,
            idle_wait=idle,
            shutdown_requested=stopped.is_set,
            readiness=ready,
        )
    elif mode == "webhook":
        process = compose_environment_source_webhook_role_process(
            env, now=clock.now, shutdown_requested=stopped.is_set, readiness=ready
        )
    else:

        def connect():  # type: ignore[no-untyped-def]
            return psycopg.connect(env["FYRALIS_DATABASE_URL"])

        ledger = EvidenceLedger(connect, clock=clock)

        def descriptor(authority):  # type: ignore[no-untyped-def]
            installation = authority.installation
            result = SourceDescriptor(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                descriptor_version=1,
                source_type="github",
                semantic_role="attributed GitHub work record",
                authority_notes="administrator-selected local qualification repository",
                freshness_notes="native GitHub acquisition",
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            )
            ledger.register_source(result)
            return result

        capability = github_v3_ingestion_capability(
            authority_store=PostgresGitHubInstallationAuthorityStore(connect),
            producer_versions=ProducerVersionsV1(
                connector_version="github-native-v1",
                parser_version="github-parser-v1",
                normalizer_version="github-normalizer-v1",
            ),
            descriptor_loader=descriptor,
            coordinator=IngestionCoordinator(
                connect, ledger, clock=clock.now, accepted_normalizer_version="github-normalizer-v1"
            ),
        )
        process = compose_concrete_evidence_coordinator_role_process(
            env,
            capabilities=StaticIngestionCapabilitiesV1((capability,)),
            configuration=EvidenceCoordinatorRuntimeConfigV1(
                normalized_consumer_kafka=_kafka_configuration(env),
                consumer_group_id="github-local-canonical-v1",
                cluster_id="github-local",
            ),
            normalized_transport_password=lambda: None,
            database_url=lambda: env["FYRALIS_DATABASE_URL"],
            clock=clock.now,
            idle_wait=idle,
            shutdown_requested=stopped.is_set,
            readiness=ready,
        )
    print(f"GitHub local {mode}: composed", flush=True)
    health = (
        start_code_readiness_server(lambda: process.probe(ProbeKind.READY).ok)
        if mode == "code"
        else None
    )
    try:
        process.run()
    finally:
        if health is not None:
            health.shutdown()
            health.server_close()
        READY_FILE.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
