"""Standalone Fyralis-owned Jira authorization service, separate from BYOC roles."""

from __future__ import annotations

import argparse
import ipaddress
import json
import signal
import ssl
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import SecretStr

from fyralis.app.jira_byoc_broker import JiraBrokerEnrollment, JiraByocBroker
from fyralis.app.jira_byoc_http import JiraBrokerHttpApp, jira_broker_http_server
from fyralis.app.jira_byoc_provider import AtlassianJiraBrokerProvider
from fyralis.app.jira_byoc_store import EncryptedJiraBrokerStore


def private_file(path: Path, limit: int = 65536) -> bytes:
    if (
        path.is_symlink()
        or not path.is_file()
        or path.stat().st_mode & 0o077
        or path.stat().st_size > limit
    ):
        raise ValueError("Authorization configuration/key file must be bounded and private")
    return path.read_bytes()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--listen", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8793)
    parser.add_argument("--tls-certificate", type=Path)
    parser.add_argument("--tls-key", type=Path)
    parser.add_argument(
        "--fence-restored-state",
        action="store_true",
        help="Invalidate restored grants; require reviewed successor authorization before serving",
    )
    args = parser.parse_args()
    address = ipaddress.ip_address(args.listen)
    if bool(args.tls_certificate) != bool(args.tls_key) or (
        not address.is_loopback and not args.tls_key
    ):
        parser.error("Nonloopback authorization service requires TLS certificate and private key")
    config = json.loads(private_file(args.config))
    if set(config) != {
        "origin",
        "client_id",
        "client_secret_file",
        "encryption_key_file",
        "state_path",
        "enrollments",
    }:
        parser.error("Invalid authorization service configuration fields")
    origin = urlsplit(config["origin"])
    if (
        origin.scheme != "https"
        or not origin.hostname
        or origin.username
        or origin.path not in {"", "/"}
        or origin.query
        or origin.fragment
    ):
        parser.error("Authorization callback origin must be an exact HTTPS origin")
    provider = AtlassianJiraBrokerProvider(
        origin=config["origin"],
        client_id=config["client_id"],
        client_secret=SecretStr(private_file(Path(config["client_secret_file"])).decode().strip()),
    )
    store = EncryptedJiraBrokerStore(
        Path(config["state_path"]),
        encryption_key=private_file(Path(config["encryption_key_file"])).strip(),
    )
    broker = JiraByocBroker(
        store=store,
        provider=provider,
        enrollments=tuple(JiraBrokerEnrollment(**v) for v in config["enrollments"]),
        now=time.time,
    )
    if args.fence_restored_state:
        broker.fence_restored_state()
        print("Restored Jira grants fenced; start normally after reviewed recovery.")
        return
    server = jira_broker_http_server(JiraBrokerHttpApp(broker), (args.listen, args.port))
    if args.tls_key:
        private_file(args.tls_key)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(args.tls_certificate, args.tls_key)
        server.socket = context.wrap_socket(server.socket, server_side=True)

    def stop(*_args: object) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
