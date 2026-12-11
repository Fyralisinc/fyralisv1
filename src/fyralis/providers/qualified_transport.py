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
    CodexCliDeliveryInterrupted,
    CodexCliInputReservation,
    CodexCliTimeout,
    NativeStageComplete,
    ProcessRunner,
    native_assimilation_recovery,
    native_stage_terminal,
)
from fyralis.providers.conversation_usage import (
    SETTLED_NATIVE_CLI_DELIVERY_LOSS,
    settled_http_usage,
)
from fyralis.providers.model_confinement import NETWORK_POLICY as NETWORK_POLICY
from fyralis.providers.model_confinement import confined_model_command
from fyralis.providers.pursuit_dispatch import PursuitGatewayAllowance, current_dispatch

if TYPE_CHECKING:
    from fyralis.providers.codex_cli import CodexCliProvider
    from fyralis.providers.codex_transport import CodexCliConfig
    from fyralis.providers.work import CodexWorkModel
    from fyralis.providers.workflow_authoring import CodexWorkflowAuthoringModel

LANES = {"ask", "authoring_selection", "work_A", "work_B", "work_C"}
PROVIDER = "fyralis_qualification"
_MAX_JSON_PADDING = 1024


def _check_work_output_schema(request: dict[str, Any]) -> None:
    """Check the strict object contract of the actual outgoing Work request."""
    text = request.get("text")
    output_format = text.get("format") if isinstance(text, dict) else None
    schema = output_format.get("schema") if isinstance(output_format, dict) else None
    if (
        not isinstance(output_format, dict)
        or output_format.get("type") != "json_schema"
        or not isinstance(schema, dict)
        or schema.get("type") != "object"
    ):
        raise PursuitDispatchDenied("Work model output requires a structured object schema")

    def check(node: object, path: str) -> None:
        if not isinstance(node, dict):
            return
        if node.get("type") == "object" or "properties" in node or "additionalProperties" in node:
            properties = node.get("properties")
            required = node.get("required")
            if (
                node.get("type") != "object"
                or node.get("additionalProperties") is not False
                or not isinstance(properties, dict)
                or not isinstance(required, list)
                or not all(isinstance(key, str) for key in required)
                or len(required) != len(properties)
                or set(required) != properties.keys()
            ):
                raise PursuitDispatchDenied(f"Work model output has an invalid object at {path}")
        for keyword in ("properties", "$defs", "definitions"):
            children = node.get(keyword)
            if isinstance(children, dict):
                for name, child in children.items():
                    check(child, f"{path}.{keyword}.{name}")
        for keyword in ("anyOf", "oneOf", "allOf", "prefixItems"):
            children = node.get(keyword)
            if isinstance(children, list):
                for index, child in enumerate(children):
                    check(child, f"{path}.{keyword}[{index}]")
        if "items" in node:
            check(node["items"], f"{path}.items")

    check(schema, "schema")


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
        recover_native_delivery: bool = False,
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
                    if lane.startswith("work_"):
                        _check_work_output_schema(request)
                    contact = owner.allowance.reserve(lane, inference, raw)
                except PursuitDispatchDenied as error:
                    if owner.denial is None:
                        owner.denial = error
                    owner.allowance._append(
                        {
                            "event": "admission_denied",
                            "code": error.error_code,
                            "message": str(error),
                        }
                    )
                    self.send_error(403, error.error_code)
                    return
                except Exception as error:
                    self.send_error(403, type(error).__name__)
                    return
                response_raw, status, failure = bytearray(), None, None
                client_failure = None
                upstream_complete = False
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
                        client_open = False
                        client_failure = failure = type(error).__name__
                    while True:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise TimeoutError("Original provider/campaign deadline exhausted")
                        if getattr(remote, "sock", None) is not None:
                            remote.sock.settimeout(remaining)
                        data = response.read1(65536)
                        if not data:
                            upstream_complete = True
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
                                client_open = False
                                client_failure = failure = type(error).__name__
                        # A disconnected consumer does not cancel receipt settlement. Drain this
                        # already charged response within its original deadline, without retry.
                except Exception as error:
                    failure = type(error).__name__
                finally:
                    remote.close()
                    raw_response = bytes(response_raw)
                    if (
                        recover_native_delivery
                        and upstream_complete
                        and client_failure in {"BrokenPipeError", "ConnectionResetError"}
                        and settled_http_usage(raw_response, status, failure) is not None
                    ):
                        owner.allowance._append(
                            {
                                "event": "native_cli_delivery_lost",
                                "request_id": contact,
                                "client_error": client_failure,
                            }
                        )
                        failure = SETTLED_NATIVE_CLI_DELIVERY_LOSS
                    owner.allowance.finish(contact, inference, raw_response, status, failure)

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
                try:
                    self.require_proof()
                    self.authorize_contact(scope.pursuit_id)
                    if scope.require_live_gate is None:
                        raise PermissionError("Missing native pursuit gate")
                    scope.require_live_gate()
                except PermissionError as error:
                    # Preserve a known pre-contact denial through the CLI and gateway.
                    raise PursuitDispatchDenied(str(error)) from error

            permit()  # Before filesystem, credentials or process construction.
            contact = self.receipts / ("stage-" + uuid4().hex)
            contact.mkdir(parents=True)
            private = contact / "private-model-home"
            private.mkdir(mode=0o700)

            def save_response(key: str, raw: bytes) -> None:
                (contact / (key + ".body")).write_bytes(raw)

            allowance = None
            gateway = None
            diagnostics: list[dict[str, object]] = []
            timeout_error: CodexCliTimeout | None = None
            recover_native_delivery = native_assimilation_recovery.get()
            process_returned = False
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
                    if terminal.prepare_contact is not None:
                        command, prompt = terminal.prepare_contact(command, prompt)
                gateway = ModelGateway(
                    allowance,
                    upstream=self.upstream,
                    native_terminal=terminal,
                    allow_model_tools=scope.allow_model_tools,
                    recover_native_delivery=recover_native_delivery,
                )

                def check_contact() -> None:
                    if abort is not None:
                        abort()
                    if recover_native_delivery and isinstance(
                        gateway.denial, CodexCliInputReservation
                    ):
                        raise gateway.denial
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
                (contact / "prompt.txt").write_text(prompt)
                with confined_model_command(
                    args,
                    workspace=workspace,
                    contact=contact,
                    environment=safe,
                    gateway_url=gateway.url,
                ) as wrapped:
                    completed = _run_process(
                        wrapped,
                        prompt,
                        workspace,
                        min(timeout, allowance.real_deadline - time.monotonic()),
                        diagnostic_sink=diagnostics.append,
                        abort=check_contact
                        if terminal is not None or recover_native_delivery
                        else abort,
                    )
                process_returned = True
                return completed
            except CodexCliTimeout as error:
                timeout_error = error
                raise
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
                denial = gateway.denial if gateway is not None else None
                if denial is not None and not isinstance(denial, CodexCliInputReservation):
                    raise denial
                if allowance is not None and (timeout_error is not None or recover_native_delivery):
                    reserved = [
                        event["request_id"]
                        for event in allowance.events
                        if event["event"] == "reserved"
                    ]
                    settled = [event for event in allowance.events if event["event"] == "settled"]
                    accounted = bool(reserved) and reserved == [
                        event["request_id"] for event in settled if event.get("known") is True
                    ]
                    if isinstance(denial, CodexCliInputReservation):
                        denial.usage_settled = (
                            recover_native_delivery
                            and accounted
                            and not any(
                                event.get("failure") or event["event"] == "transport_denied"
                                for event in allowance.events
                            )
                        )
                        raise denial
                    resumable_loss = (
                        recover_native_delivery
                        and accounted
                        and (
                            [event["failure"] for event in settled if event.get("failure")]
                            == [SETTLED_NATIVE_CLI_DELIVERY_LOSS]
                        )
                        and not any(
                            event["event"] in {"admission_denied", "transport_denied"}
                            for event in allowance.events
                        )
                    )
                    # The old gateway remains stopped. Only the native coordinator
                    # may start a fresh stage after checking its saved checkpoint.
                    if timeout_error is not None:
                        timeout_error.usage_settled = accounted and (
                            not allowance.blocked or resumable_loss
                        )
                    elif process_returned and resumable_loss:
                        raise CodexCliDeliveryInterrupted(
                            "The settled model response did not reach the local CLI"
                        )
                if denial is not None:
                    raise denial

        return run
