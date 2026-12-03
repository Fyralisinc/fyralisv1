"""Strict loopback synthetic HTTP provider, serving frozen fabricated bytes."""

from __future__ import annotations

import contextlib
import hashlib
import json
import ssl
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

from .types import ErpBoundsV1, ErpProviderFailure, ErpRawPageV1, decode_page


class SyntheticCorpus:
    def __init__(self, manifest_path: Path):
        self.root = manifest_path.parent
        manifest = json.loads(manifest_path.read_bytes())
        self.profile = manifest["profile"]
        self.entries: list[dict[str, Any]] = manifest["entries"]
        self._entries: dict[tuple[str, str, str, str], dict[str, Any]] = {
            (e["company_id"], e["resource_kind"], e["lane"], e["cursor_before"]): e
            for e in self.entries
        }
        if len(self._entries) != len(self.entries):
            raise ValueError("duplicate synthetic corpus position")
        for entry in self.entries:
            raw = (self.root / entry["path"]).read_bytes()
            if (
                hashlib.sha256(raw).hexdigest() != entry["raw_sha256"]
                or len(raw) != entry["raw_length_bytes"]
            ):
                raise ValueError("synthetic corpus integrity mismatch")

    def entry(self, company: str, resource: str, lane: str, cursor: str) -> dict[str, Any]:
        try:
            return self._entries[company, resource, lane, cursor]
        except KeyError as error:
            raise ErpProviderFailure("scope_or_cursor_mismatch") from error

    def initial_cursor(self, company: str, resource: str, lane: str) -> str:
        matches = [
            e
            for e in self.entries
            if (e["company_id"], e["resource_kind"], e["lane"], e["sequence"])
            == (company, resource, lane, 0)
        ]
        if len(matches) != 1:
            raise ErpProviderFailure("scope_or_cursor_mismatch")
        return str(matches[0]["cursor_before"])


class SyntheticErpService:
    def __init__(
        self,
        corpus: SyntheticCorpus,
        *,
        bind_host: str = "127.0.0.1",
        port: int = 0,
        ssl_context: ssl.SSLContext | None = None,
        initial_concurrency: int = 1,
    ):
        if initial_concurrency not in {1, 4}:
            raise ValueError("synthetic concurrency barrier must be one or four")
        self.condition = threading.Condition()
        self.initial_concurrency = initial_concurrency
        self.barrier_open = initial_concurrency == 1
        self.active = 0
        self.max_active = 0
        self.active_company: dict[str, int] = {}
        self.max_company: dict[str, int] = {}
        self.corpus = corpus
        self.reads = 0
        self.fault: str | None = None
        self.response_override: bytes | None = None
        service = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_: Any) -> None:
                pass

            def do_GET(self) -> None:
                with service.condition:
                    service.reads += 1
                try:
                    query = parse_qs(urlsplit(self.path).query, strict_parsing=True)
                except ValueError:
                    self.send_error(400)
                    return
                if (
                    urlsplit(self.path).path != "/page"
                    or set(query) != {"company", "resource", "lane", "cursor", "limit"}
                    or any(len(v) != 1 for v in query.values())
                ):
                    self.send_error(400)
                    return
                company, resource, lane, cursor, limit = (
                    query[k][0] for k in ("company", "resource", "lane", "cursor", "limit")
                )
                if (
                    self.headers.get("Authorization") != f"Bearer fabricated-{company}"
                    or service.fault == "credential_expired"
                ):
                    self.send_error(401)
                    return
                if service.fault == "terminal_denial":
                    self.send_error(403)
                    return
                if service.fault in {"rate_limit", "outage"}:
                    self.send_response(429 if service.fault == "rate_limit" else 503)
                    self.send_header("Retry-After", "1")
                    self.end_headers()
                    return
                if service.fault == "timeout":
                    time.sleep(0.15)
                try:
                    if not limit.isdecimal() or not 1 <= int(limit) <= 8:
                        raise ErpProviderFailure("record_limit")
                    entry = corpus.entry(company, resource, lane, cursor)
                    if entry["record_count"] > int(limit):
                        raise ErpProviderFailure("record_limit")
                    raw = (corpus.root / entry["path"]).read_bytes()
                except ErpProviderFailure:
                    self.send_error(400)
                    return
                if service.response_override is not None:
                    raw = service.response_override
                if service.fault == "malformed":
                    raw = b"{"
                if service.fault == "oversize":
                    raw = b"x" * 65537
                with service.condition:
                    service.active += 1
                    service.max_active = max(service.max_active, service.active)
                    service.active_company[company] = service.active_company.get(company, 0) + 1
                    service.max_company[company] = max(
                        service.max_company.get(company, 0), service.active_company[company]
                    )
                    if service.active >= service.initial_concurrency:
                        service.barrier_open = True
                        service.condition.notify_all()
                try:
                    with service.condition:
                        ready = service.condition.wait_for(lambda: service.barrier_open, timeout=1)
                    if not ready:
                        self.send_response(503)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                        self.wfile.write(raw)
                finally:
                    with service.condition:
                        service.active -= 1
                        service.active_company[company] -= 1

        self.server = ThreadingHTTPServer((bind_host, port), Handler)
        if ssl_context is not None:
            self.server.socket = ssl_context.wrap_socket(self.server.socket, server_side=True)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.endpoint = (
            f"{'https' if ssl_context else 'http'}://127.0.0.1:{self.server.server_port}/page"
        )

    def health(self) -> dict[str, Any]:
        with self.condition:
            return {
                "provider_reads": self.reads,
                "active": self.active,
                "max_active_global": self.max_active,
                "max_active_per_company": dict(self.max_company),
                "initial_concurrency_barrier": self.initial_concurrency,
                "barrier_open": self.barrier_open,
            }

    def __enter__(self) -> SyntheticErpService:
        self.thread.start()
        return self

    def __exit__(self, *_: Any) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()


def read_page(
    *,
    endpoint: str,
    company_id: str,
    resource_kind: str,
    lane: str,
    cursor_before: str,
    installation_generation: int,
    resolve_credential: Callable[[], str],
    bounds: ErpBoundsV1,
    ssl_context: ssl.SSLContext | None = None,
) -> ErpRawPageV1:
    parsed = urlsplit(endpoint)
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.hostname not in {"127.0.0.1", "erp-provider.test"}
        or (
            parsed.hostname == "erp-provider.test"
            and (parsed.scheme != "https" or ssl_context is None)
        )
        or parsed.path != "/page"
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
    ):
        raise ErpProviderFailure("invalid_synthetic_endpoint")
    query = urlencode(
        {
            "company": company_id,
            "resource": resource_kind,
            "lane": lane,
            "cursor": cursor_before,
            "limit": bounds.max_records,
        }
    )
    credential = resolve_credential()
    request = Request(f"{endpoint}?{query}", headers={"Authorization": f"Bearer {credential}"})
    try:
        with urlopen(request, timeout=bounds.timeout_seconds, context=ssl_context) as response:
            raw = response.read(bounds.max_payload_bytes + 1)
    except HTTPError as error:
        kinds = {
            401: "credential_expired",
            403: "terminal_denial",
            429: "rate_limit",
            503: "outage",
        }
        kind = kinds.get(error.code, "scope_or_cursor_mismatch")
        raise ErpProviderFailure(
            kind, retry_after_seconds=1 if error.code in (429, 503) else None
        ) from None
    except (URLError, TimeoutError, OSError):
        raise ErpProviderFailure("timeout", retry_after_seconds=1) from None
    return decode_page(
        raw,
        company_id=company_id,
        resource_kind=resource_kind,
        cursor_before=cursor_before,
        installation_generation=installation_generation,
        bounds=bounds,
    )
