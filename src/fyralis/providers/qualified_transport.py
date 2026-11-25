"""Qualified CLI egress shared by normal Goal execution and retained trial runners.

Construction grants no allowance, reads no credentials and starts no gateway. Each runner
contact captures the native pursuit scope, verifies proof/spending, confines egress and
settles every physical response before removing its private model home.
"""

from __future__ import annotations

import http.client
import json
import os
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, cast
from uuid import uuid4

from fyralis.foundation import PursuitDispatchDenied
from fyralis.providers.codex_transport import (
    NativeStageComplete, ProcessRunner, native_stage_terminal,
)
from fyralis.providers.pursuit_dispatch import PursuitGatewayAllowance, current_dispatch

if TYPE_CHECKING:
    from fyralis.providers.codex_cli import CodexCliProvider
    from fyralis.providers.codex_transport import CodexCliConfig
    from fyralis.providers.work import CodexWorkModel
    from fyralis.providers.workflow_authoring import CodexWorkflowAuthoringModel

LANES = {"ask", "authoring_selection", "work_A", "work_B", "work_C"}
NETWORK_POLICY = (
    '(version 1)(allow default)(deny network*)(allow network-outbound (remote ip "localhost:*"))'
)
PROVIDER = "fyralis_qualification"
_MAX_JSON_PADDING = 1024


class _StructuredStreamProgress:
    """Detect sustained JSON padding in Responses SSE output, across chunk boundaries."""

    def __init__(self) -> None:
        self.partial_line = b""
        self.in_string = False
        self.escaped = False
        self.padding = 0
        self.depth = 0
        self.complete = False

    def stalled(self, data: bytes) -> bool:
        *lines, self.partial_line = (self.partial_line + data).split(b"\n")
        for line in lines:
            if not line.startswith(b"data: "):
                continue
            try:
                event = json.loads(line[6:])
            except (ValueError, UnicodeError):
                continue
            if not isinstance(event, dict):
                continue
            if event.get("type") == "response.output_text.done":
                self.in_string, self.escaped, self.padding = False, False, 0
                self.depth, self.complete = 0, False
                continue
            if event.get("type") != "response.output_text.delta":
                continue
            delta = event.get("delta")
            if not isinstance(delta, str):
                continue
            for char in delta:
                if self.complete:
                    break
                if self.in_string:
                    if self.escaped:
                        self.escaped = False
                    elif char == "\\":
                        self.escaped = True
                    elif char == '"':
                        self.in_string = False
                elif char in " \t\r\n":
                    self.padding += 1
                    if self.padding >= _MAX_JSON_PADDING:
                        return True
                else:
                    self.padding = 0
                    self.in_string = char == '"'
                    if char in "{[":
                        self.depth += 1
                    elif char in "}]" and self.depth > 0:
                        self.depth -= 1
                        self.complete = self.depth == 0
        return False


class GatewayAllowance(Protocol):
    model: str
    closing: bool
    blocked: bool
    real_deadline: float
    call_timeout: float

    def reserve(self, lane: str, inference: bool, raw: bytes) -> str: ...
    def finish(
        self, contact: str, inference: bool, raw: bytes, status: int | None, failure: str | None
    ) -> None: ...
    def _append(self, event: dict[str, Any]) -> None: ...


def provider_options(base_url: str) -> tuple[str, ...]:
    return (
        "analytics.enabled=false",
        "feedback.enabled=false",
        'otel.exporter="none"',
        'otel.trace_exporter="none"',
        'otel.metrics_exporter="none"',
        f'model_provider="{PROVIDER}"',
        f'model_providers.{PROVIDER}.name="Bounded OpenAI qualification"',
        f'model_providers.{PROVIDER}.base_url="{base_url}"',
        f"model_providers.{PROVIDER}.requires_openai_auth=true",
        f'model_providers.{PROVIDER}.wire_api="responses"',
        f"model_providers.{PROVIDER}.request_max_retries=0",
        f"model_providers.{PROVIDER}.stream_max_retries=0",
        f"model_providers.{PROVIDER}.supports_websockets=false",
    )


class ModelGateway:
    def __init__(
        self,
        allowance: GatewayAllowance,
        *,
        upstream: tuple[str, str] | None = None,
        native_terminal: threading.Event | None = None,
        allow_model_tools: bool = True,
    ) -> None:
        self.allowance = allowance
        self.native_terminal = native_terminal
        self.upstream = upstream or ("chatgpt.com", "/backend-api/codex")
        self.events: list[dict[str, Any]] = []
        self.denial: PursuitDispatchDenied | None = None
        self.forward_lock = threading.Lock()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, format: str, *args: Any) -> None:
                pass

            def do_CONNECT(self) -> None:
                # No opaque upstream tunnel can bypass per-HTTP-request accounting.
                owner.events.append({"target": self.path, "allowed": False})
                if hasattr(owner.allowance, "_append"):
                    # The CLI makes background requests to its model host at startup.
                    # Refuse those tunnels without poisoning the separately metered route.
                    model_host = self.path == owner.upstream[0] + ":443"
                    if not model_host:
                        owner.allowance.blocked = True
                    owner.allowance._append(
                        {
                            "event": "model_tunnel_denied" if model_host else "transport_denied",
                            "target": self.path,
                        }
                    )
                self.send_error(403, "Opaque external tunnels are disabled")

            def do_GET(self) -> None:
                self.forward()

            def do_POST(self) -> None:
                self.forward()

            def forward(self) -> None:
                with owner.forward_lock:
                    self.forward_serial()

            def forward_serial(self) -> None:
                parts = self.path.split("/", 3)
                lane = parts[1] if len(parts) == 4 else ""
                endpoint = parts[3] if len(parts) == 4 and parts[2] == "v1" else ""
                if lane not in LANES or endpoint.split("?")[0] not in {"responses", "models"}:
                    owner.events.append({"target": self.path, "allowed": False})
                    if hasattr(owner.allowance, "_append"):
                        owner.allowance.blocked = True
                        owner.allowance._append({"event": "transport_denied", "target": self.path})
                    self.send_error(403)
                    return
                raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                inference = self.command == "POST" and endpoint == "responses"
                if not inference and not (self.command == "GET" and endpoint.startswith("models")):
                    self.send_error(403)
                    return
                if not inference:
                    # Frozen zero-call catalog, not another provider request.
                    catalog = (
                        Path(__file__).with_name("unfamiliar_work_model_catalog.json").read_bytes()
                    )
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(catalog)))
                    with suppress(OSError):
                        self.end_headers()
                        self.wfile.write(catalog)
                    return
                if owner.native_terminal is not None and owner.native_terminal.is_set():
                    with suppress(OSError):
                        self.send_error(409, "The native stage has already completed")
                    return
                request = json.loads(raw)
                if request.get("model") != owner.allowance.model:
                    self.send_error(403, "Model differs from frozen configuration")
                    return
                if not allow_model_tools:
                    # The CLI can add built-in tools even to a stateless structured stage.
                    request["tools"] = []
                    request["tool_choice"] = "none"
                    raw = json.dumps(request, separators=(",", ":")).encode()
                progress = None
                if request.get("stream") is True:
                    text = request.get("text")
                    fmt = text.get("format") if isinstance(text, dict) else None
                    if isinstance(fmt, dict) and fmt.get("type") == "json_schema":
                        progress = _StructuredStreamProgress()
                try:
                    contact = owner.allowance.reserve(lane, inference, raw)
                except PursuitDispatchDenied as error:
                    if owner.denial is None:
                        owner.denial = error
                    owner.allowance._append({"event": "admission_denied", "code": error.error_code})
                    self.send_error(403, error.error_code)
                    return
                except Exception as error:
                    self.send_error(403, type(error).__name__)
                    return
                response_raw, status, failure = bytearray(), None, None
                deadline = min(
                    time.monotonic() + getattr(owner.allowance, "call_timeout", 300),
                    getattr(owner.allowance, "real_deadline", float("inf")),
                )
                remote = http.client.HTTPSConnection(
                    owner.upstream[0], timeout=max(0.05, deadline - time.monotonic())
                )
                try:
                    headers = {
                        k: v
                        for k, v in self.headers.items()
                        if k.lower()
                        not in {
                            "host",
                            "connection",
                            "proxy-connection",
                            "accept-encoding",
                            "content-length",
                        }
                    }
                    headers["Accept-Encoding"] = "identity"
                    remote.request(
                        self.command,
                        owner.upstream[1] + "/" + endpoint,
                        body=raw or None,
                        headers=headers,
                    )
                    response = remote.getresponse()
                    status = response.status
                    client_open = True
                    try:
                        self.send_response(status)
                        for key, value in response.getheaders():
                            if key.lower() not in {
                                "transfer-encoding",
                                "connection",
                                "content-length",
                            }:
                                self.send_header(key, value)
                        self.send_header("Connection", "close")
                        self.end_headers()
                    except OSError as error:
                        client_open, failure = False, type(error).__name__
                    while True:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise TimeoutError("Original provider/campaign deadline exhausted")
                        if getattr(remote, "sock", None) is not None:
                            remote.sock.settimeout(remaining)
                        data = response.read1(65536)
                        if not data:
                            break
                        response_raw.extend(data)
                        if progress is not None and progress.stalled(data):
                            failure = "StructuredOutputStalled"
                            break
                        if client_open:
                            try:
                                self.wfile.write(data)
                                self.wfile.flush()
                            except OSError as error:
                                client_open, failure = False, type(error).__name__
                        # A disconnected consumer does not cancel receipt settlement. Drain this
                        # already charged response within its original deadline, without retry.
                except Exception as error:
                    failure = type(error).__name__
                finally:
                    remote.close()
                    owner.allowance.finish(contact, inference, bytes(response_raw), status, failure)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        return "http://127.0.0.1:" + str(self.server.server_address[1])

    def close(self) -> None:
        self.allowance.closing = True
        self.server.shutdown()
        with self.forward_lock:
            pass  # Settle any already reserved response before the ledger can be closed.
        self.server.server_close()
        self.thread.join(timeout=5)


class QualifiedPursuitTransport:
    def __init__(
        self,
        *,
        model: str,
        require_proof: Callable[[], None],
        authorize_contact: Callable[[str], None],
        receipts: Path,
        auth_source: Path,
        upstream: tuple[str, str] = ("chatgpt.com", "/backend-api/codex"),
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        call_timeout: float = 120,
        host_reserve: Callable[[bytes], str] | None = None,
        host_finish: Callable[[str, bytes, int | None, str | None], None] | None = None,
    ):
        self.model, self.require_proof, self.authorize_contact = (
            model,
            require_proof,
            authorize_contact,
        )
        self.receipts, self.auth_source, self.upstream = receipts, auth_source, upstream
        self.now, self.call_timeout = now, call_timeout
        self.host_reserve, self.host_finish = host_reserve, host_finish

    def models(
        self, config: CodexCliConfig
    ) -> tuple[CodexCliProvider, CodexWorkModel, CodexWorkflowAuthoringModel]:
        from fyralis.providers.codex_cli import CodexCliProvider
        from fyralis.providers.codex_transport import ToolProcessRunner
        from fyralis.providers.work import CodexWorkModel
        from fyralis.providers.workflow_authoring import CodexWorkflowAuthoringModel

        if config.model != self.model:
            raise PermissionError("Model differs from the qualified transport")
        semantic = CodexCliProvider(
            config,
            runner=self.runner("ask"),
            tool_runner=cast(ToolProcessRunner, self.runner("ask")),
        )
        return (
            semantic,
            CodexWorkModel(config, runner=self.runner("work_A")),
            CodexWorkflowAuthoringModel(config, runner=self.runner("authoring_selection")),
        )

    def runner(self, lane: str) -> ProcessRunner:
        if lane not in LANES:
            raise ValueError("Unknown qualified model lane")

        def run(
            command: tuple[str, ...],
            prompt: str,
            workspace: Path,
            timeout: float,
            environment: dict[str, str] | None = None,
            abort: Callable[[], None] | None = None,
        ) -> subprocess.CompletedProcess[str]:
            from fyralis.providers.codex_transport import _run_process

            scope = current_dispatch()
            if scope is None or scope.provider_free:
                raise PermissionError(
                    "Qualified transport requires an admitted physical pursuit scope"
                )

            def permit() -> None:
                self.require_proof()
                self.authorize_contact(scope.pursuit_id)
                if scope.require_live_gate is None:
                    raise PermissionError("Missing native pursuit gate")
                scope.require_live_gate()

            permit()  # Before filesystem/credentials/process construction.
            contact = self.receipts / ("stage-" + uuid4().hex)
            contact.mkdir(parents=True)
            private = contact / "private-model-home"
            private.mkdir(mode=0o700)

            def save_response(key: str, raw: bytes) -> None:
                (contact / (key + ".body")).write_bytes(raw)

            allowance = None
            gateway = None
            diagnostics: list[dict[str, object]] = []
            try:
                allowance = PursuitGatewayAllowance(
                    replace(scope, require_live_gate=permit),
                    model=self.model,
                    now=self.now,
                    call_timeout=min(self.call_timeout, timeout),
                    record_response=save_response,
                    host_reserve=self.host_reserve,
                    host_finish=self.host_finish,
                )
                shutil.copyfile(self.auth_source, private / "auth.json")
                (private / "auth.json").chmod(0o600)
                terminal = native_stage_terminal.get()
                if terminal is not None:
                    terminal.metered = True
                gateway = ModelGateway(
                    allowance, upstream=self.upstream, native_terminal=terminal,
                    allow_model_tools=scope.allow_model_tools,
                )

                def check_contact() -> None:
                    if abort is not None:
                        abort()
                    if terminal is None or not terminal.is_set():
                        return
                    # Never interrupt a response while its physical usage is being settled.
                    if not gateway.forward_lock.acquire(blocking=False):
                        return
                    try:
                        if not allowance.blocked and any(
                            event["event"] == "settled" and event.get("known")
                            for event in allowance.events
                        ):
                            allowance.closing = True
                            raise NativeStageComplete(
                                "Native result is durable and model usage is settled"
                            )
                    finally:
                        gateway.forward_lock.release()

                args = list(command[:-1])
                for option in provider_options(gateway.url + "/" + lane + "/v1"):
                    args.extend(["--config", option])
                args.append(command[-1])
                safe = {
                    "PATH": os.environ["PATH"],
                    "HOME": str(workspace),
                    "TMPDIR": str(contact),
                    "LANG": "en_US.UTF-8",
                    **(environment or {}),
                    "CODEX_HOME": str(private),
                    "HTTP_PROXY": gateway.url,
                    "HTTPS_PROXY": gateway.url,
                    "ALL_PROXY": gateway.url,
                    "NO_PROXY": "127.0.0.1,localhost,::1",
                }
                wrapped = (
                    "/usr/bin/sandbox-exec",
                    "-p",
                    NETWORK_POLICY,
                    "/usr/bin/env",
                    "-i",
                    *(k + "=" + v for k, v in safe.items()),
                    *args,
                )
                (contact / "prompt.txt").write_text(prompt)
                return _run_process(
                    wrapped,
                    prompt,
                    workspace,
                    min(timeout, allowance.real_deadline - time.monotonic()),
                    diagnostic_sink=diagnostics.append,
                    abort=check_contact if terminal is not None else abort,
                )
            finally:
                if gateway is not None:
                    gateway.close()
                response = (
                    Path(command[command.index("--output-last-message") + 1])
                    if "--output-last-message" in command
                    else None
                )
                if response is not None and response.exists():
                    shutil.copyfile(response, contact / "response.json")
                (contact / "transport.json").write_text(
                    json.dumps(
                        {
                            "events": allowance.events if allowance else [],
                            "diagnostics": diagnostics,
                            "closed": True,
                        },
                        indent=2,
                    )
                )
                shutil.rmtree(private)
                if gateway is not None and gateway.denial is not None:
                    raise gateway.denial

        return run
