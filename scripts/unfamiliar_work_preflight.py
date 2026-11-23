"""Provider-free authority restoration and installed-CLI capture gates."""

import hashlib
import json
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fyralis.providers.codex_transport import CodexCliConfig, _command


def model_config():
    config = CodexCliConfig(model="gpt-6.1-sol", reasoning_effort="medium", timeout_seconds=300)
    executable = str(Path(shutil.which(config.executable) or config.executable).resolve())
    return {
        "model": config.model,
        "reasoning_effort": config.reasoning_effort,
        "timeout_seconds": config.timeout_seconds,
        "executable": executable,
    }


def cli_capture(directory=None):
    """Actual installed CLI + production runner/gateway; upstream is strictly loopback."""
    import socket
    import time
    from unittest.mock import patch

    from fyralis.providers.codex_cli import _mcp_command_config
    from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
    from scripts.qualify_unfamiliar_company_work import source_manifest
    from scripts.unfamiliar_work_transport import LANES, ModelAllowance, ModelGateway

    config = model_config()
    manifest = source_manifest()
    captured = []
    message = {
        "id": "msg_g0",
        "type": "message",
        "status": "completed",
        "role": "assistant",
        "phase": "final_answer",
        "content": [
            {"type": "output_text", "text": '{"ok":true}', "annotations": [], "logprobs": []}
        ],
    }
    response = {
        "id": "resp_g0",
        "object": "response",
        "created_at": 0,
        "model": config["model"],
        "status": "completed",
        "output": [message],
        "usage": {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2},
    }
    events = [
        {
            "type": "response.created",
            "response": {**response, "status": "in_progress", "output": []},
        },
        {"type": "response.output_item.done", "output_index": 0, "item": message},
        {"type": "response.completed", "response": response},
    ]
    payload = b"".join(
        (
            "event: " + e["type"] + "\ndata: " + json.dumps({**e, "sequence_number": i}) + "\n\n"
        ).encode()
        for i, e in enumerate(events)
    )

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            captured.append({"path": self.path, "model": data.get("model")})
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    class CaptureAllowance(ModelAllowance):
        def validate(self):
            if source_manifest() != manifest:
                raise RuntimeError("Source drift during actual startup capture")
            if self.unknown or getattr(self, "blocked", False):
                raise RuntimeError("Startup capture stopped by native transport guard")

        def _append(self, event):
            super()._append({**event, "zero_call_control": True})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    result = {}
    try:
        with tempfile.TemporaryDirectory(prefix="fyralis-cli-capture-") as temp:
            root = Path(temp)
            output = Path(directory) if directory else root / "receipts"
            output.mkdir(parents=True, exist_ok=False)
            control = object.__new__(CaptureAllowance)
            control.directory, control.path = output, output / "capture-contacts.jsonl"
            control.path.touch()
            control.model, control.started = config["model"], time.monotonic()
            control.counts, control.unknown, control.lock = (
                dict.fromkeys(LANES, 0),
                False,
                threading.Lock(),
            )
            control.private = root / "private"
            control.private.mkdir(mode=0o700)
            auth = Path.home() / ".codex/auth.json"
            control.original_auth_digest = hashlib.sha256(auth.read_bytes()).hexdigest()
            shutil.copyfile(auth, control.private / "auth.json")
            (control.private / "auth.json").chmod(0o600)
            authority = root / "capture-authority.json"
            authority.write_text('{"mode":"zero_call_loopback_only"}')
            control.freeze_setup(authority)
            control.gateway = ModelGateway(control)
            import http.client

            def loopback_upstream(host, timeout):
                assert host == "chatgpt.com", "Capture must never open a non-loopback connection"
                return http.client.HTTPConnection(
                    "127.0.0.1", server.server_address[1], timeout=timeout
                )

            schema = root / "schema.json"
            schema.write_text(
                json.dumps(
                    {
                        "type": "object",
                        "properties": {"ok": {"type": "boolean"}},
                        "required": ["ok"],
                        "additionalProperties": False,
                    }
                )
            )
            try:
                with patch(
                    "scripts.unfamiliar_work_transport.http.client.HTTPSConnection",
                    loopback_upstream,
                ):
                    runner = control.runner("ask")
                    for mode in ("plain", "mcp"):
                        target = root / (mode + "-response.json")
                        command = _command(CodexCliConfig(**config), root, schema, target)
                        if mode == "mcp":

                            def never_search(*args):
                                raise AssertionError(
                                    "Capture answer must not invoke business Search"
                                )

                            with CodexSearchMcpServer(never_search) as mcp:
                                extra = _mcp_command_config(
                                    mcp.url, mcp.token_environment_variable, 30
                                )
                                command = (*command[:-1], *extra, command[-1])
                                completed = runner(
                                    command,
                                    'Return {"ok":true}.',
                                    root,
                                    30,
                                    {mcp.token_environment_variable: mcp.token},
                                    mcp.raise_if_host_defect,
                                )
                        else:
                            completed = runner(command, 'Return {"ok":true}.', root, 30)
                        assert completed.returncode == 0, completed.stdout
                        assert json.loads(target.read_text()) == {"ok": True}
                        control.validate()
                    assert len(captured) == 2 and control.counts["ask"] == 2
                    assert all(
                        r == {"path": "/backend-api/codex/responses", "model": config["model"]}
                        for r in captured
                    )
                    # Same actual gateway refuses company egress before reservation/DNS.
                    before = sum(control.counts.values())
                    with socket.create_connection(control.gateway.server.server_address) as sock:
                        sock.sendall(b"CONNECT slack.com:443 HTTP/1.1\r\nHost: slack.com\r\n\r\n")
                        assert b"403" in sock.recv(1024)
                    assert sum(control.counts.values()) == before
                    assert control.blocked
                    result = {
                        "configuration_accepted": True,
                        "plain_and_mcp_complete": True,
                        "model_startup_tunnels_denied": sum(
                            e["target"] == "chatgpt.com:443" for e in control.gateway.events
                        ),
                        "capture_requests": captured,
                        "capture_reservations": before,
                        "company_denied_before_reservation": True,
                        "external_contacts": 0,
                        "availability_basis": (
                            "Frozen catalog and simulated stream; live availability unproven"
                        ),
                        "executable_sha256": hashlib.sha256(
                            Path(config["executable"]).read_bytes()
                        ).hexdigest(),
                        "version": subprocess.check_output(
                            [config["executable"], "--version"], text=True
                        ).strip(),
                    }
            finally:
                control.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    return result


def authority_restoration(scenario, frame):
    from scripts.unfamiliar_work_cases import counters

    host, p = scenario.host, scenario.principal
    before = counters(host.connect)
    read = host.evidence.get
    source = frame.inputs[0].reference

    def deny(tenant, reference, principal):
        return None if str(reference) == source else read(tenant, reference, principal)

    try:
        host.evidence.get = deny
        try:
            host.work.read_saved(p, frame.request.command_id)
        except PermissionError:
            pass
        else:
            raise AssertionError("Native saved read ignored source denial")
    finally:
        host.evidence.get = read
    assert host.work.read_saved(p, frame.request.command_id) == frame
    tool = next(i.tool for i in frame.invocations if i.tool.tool_id == "document.render")
    grant = host.authority.grant(p, tool)
    assert grant is not None
    revoked = grant.model_copy(update={"revoked": True})
    host.authority.put_grant(p, revoked, expected=grant)
    try:
        try:
            host.work.read_saved(p, frame.request.command_id)
        except PermissionError:
            pass
        else:
            raise AssertionError("Native saved read ignored revoked tool grant")
    finally:
        host.authority.put_grant(p, grant, expected=revoked)
    assert host.work.read_saved(p, frame.request.command_id) == frame
    assert counters(host.connect) == before
    return {
        "source_denied_restored": True,
        "tool_grant_revoked_restored": True,
        "unchanged_work_effect_counters": before,
    }
