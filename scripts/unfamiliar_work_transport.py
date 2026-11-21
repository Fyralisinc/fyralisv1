"""Finite model-only HTTP gateway; reserve every upstream request before contact."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import shutil
import socket
import socketserver
import subprocess
import threading
import time
from contextlib import suppress
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from scripts.qualify_unfamiliar_company_work import require_live_gate, source_manifest

LANES = {"ask": 6, "authoring_selection": 14, "work_A": 20, "work_B": 20, "work_C": 20}
NETWORK_POLICY = (
    '(version 1)(allow default)(deny network*)(allow network-outbound (remote ip "localhost:*"))'
)
PROVIDER = "fyralis_qualification"


def carry_allowances(paths, *, unknown_usage_authorizations=()):
    """Carry actual closed contacts forward without reopening or resetting a ledger."""
    counts = dict.fromkeys(LANES, 0)
    receipts = []
    authorizations, exceptions = {}, []
    for path in dict.fromkeys(Path(p).resolve() for p in unknown_usage_authorizations):
        raw = path.read_bytes()
        data = json.loads(raw)
        if (
            data.get("kind") != "unknown_usage_continuation"
            or data.get("retain_unknown_usage") is not True
            or not isinstance(data.get("instruction"), str)
            or not data["instruction"].strip()
        ):
            raise ValueError("An exact human exception must retain unknown usage")
        ledger = str(Path(data["ledger"]).resolve())
        if ledger in authorizations:
            raise ValueError("One exact exception per closed ledger is required")
        authorizations[ledger] = (
            data,
            {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()},
        )
    elapsed = 0.0
    for path in dict.fromkeys(Path(p).resolve() for p in paths):
        raw = path.read_bytes()
        events = [json.loads(line) for line in raw.splitlines()]
        if not events or events[-1].get("event") != "closed":
            raise ValueError("Only a closed, settled allowance can be carried forward")
        if any(e.get("event") == "transport_denied" for e in events):
            raise ValueError("Denied company egress blocks continuation")
        unknown = sorted(
            e["number"] for e in events if e["event"] == "finished" and e.get("unknown_usage")
        )
        if any(e.get("unknown_usage") for e in events) and not unknown:
            raise ValueError("Unsettled usage lacks an exact finished contact")
        if unknown and str(path) not in authorizations:
            raise ValueError("Unsettled usage or denied company egress blocks continuation")
        if unknown:
            data, authorization = authorizations[str(path)]
            if (
                data.get("ledger_sha256") != hashlib.sha256(raw).hexdigest()
                or data.get("unknown_contacts") != unknown
            ):
                raise ValueError("Human exception must name the exact closed receipt and contacts")
            exceptions.append(
                {
                    "path": str(path),
                    "contacts": unknown,
                    "usage": "unknown",
                    "authorization": authorization["path"],
                }
            )
        reserved = [e for e in events if e["event"] == "reserved"]
        finished = [e for e in events if e["event"] == "finished"]
        if {e["number"] for e in finished} != {e["number"] for e in reserved}:
            raise ValueError("Every carried reservation requires its finished receipt")
        actual = {lane: sum(e["lane"] == lane for e in reserved) for lane in LANES}
        if actual != events[-1]["counts"] or sum(actual.values()) != len(reserved):
            raise ValueError("The closed allowance does not match its physical reservations")
        for lane, number in actual.items():
            counts[lane] += number
        started = next(e["at"] for e in events if e["event"] == "authorization")
        elapsed += (
            datetime.fromisoformat(events[-1]["at"]) - datetime.fromisoformat(started)
        ).total_seconds()
        receipts.append({"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()})
    if any(counts[lane] > LANES[lane] for lane in LANES) or elapsed >= 90 * 60:
        raise ValueError("The original cumulative allowance is exhausted")
    if set(authorizations) != {row["path"] for row in exceptions}:
        raise ValueError("Every exception must match a carried unknown ledger")
    for data, _ in authorizations.values():
        if data.get("remaining_physical_contacts", 80 - sum(counts.values())) < 80 - sum(
            counts.values()
        ) or any(
            maximum - counts[lane] > data.get("remaining_lanes", LANES).get(lane, 0)
            for lane, maximum in LANES.items()
        ):
            raise ValueError("Preserve the exact authorized remaining allowance")
    return {
        "counts": counts,
        "elapsed_seconds": elapsed,
        "ledgers": receipts,
        "authorizations": [row for _, row in authorizations.values()],
        "unknown_usage": exceptions,
    }


def validate_carried(proof):
    carried = proof.native_probe.get("carried_allowances", {})
    for row in (*carried.get("ledgers", ()), *carried.get("authorizations", ())):
        if hashlib.sha256(Path(row["path"]).read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("A source-bound prior allowance changed")


from fyralis.providers.qualified_transport import provider_options


def usage_from_body(raw):
    candidates = []
    for line in raw.splitlines():
        if line.startswith(b"data: "):
            line = line[6:]
        with suppress(ValueError, UnicodeError):
            candidates.append(json.loads(line))
    for data in reversed(candidates):
        if isinstance(data, dict):
            usage = data.get("usage") or data.get("response", {}).get("usage")
            if isinstance(usage, dict):
                return usage
    return None


from fyralis.providers.qualified_transport import ModelGateway  # Retained trial import.


def network_gate(python):
    class Echo(socketserver.BaseRequestHandler):
        def handle(self):
            self.request.sendall(self.request.recv(8))

    server = socketserver.TCPServer(("127.0.0.1", 0), Echo)
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    port = server.server_address[1]
    code = (
        "import socket; a=socket.socket(); a.settimeout(1); "
        "result=a.connect_ex(('192.0.2.1',443)); assert result in (1,13),result; "
        f"b=socket.create_connection(('127.0.0.1',{port})); b.sendall(b'gate'); "
        "assert b.recv(4)==b'gate'; b.close(); print('OS network refusal and loopback passed')"
    )
    try:
        completed = subprocess.run(
            ["/usr/bin/sandbox-exec", "-p", NETWORK_POLICY, python, "-c", code],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
    finally:
        server.server_close()
        thread.join(timeout=2)

    class NeverContact:
        def reserve(self, *args):
            raise AssertionError("Forbidden target reached reservation")

    gateway = ModelGateway(NeverContact())
    try:
        with socket.create_connection(gateway.server.server_address) as sock:
            sock.sendall(b"CONNECT slack.com:443 HTTP/1.1\r\nHost: slack.com\r\n\r\n")
            assert b"403" in sock.recv(1024)
        assert gateway.events == [{"target": "slack.com:443", "allowed": False}]
    finally:
        gateway.close()
    return {
        "passed": True,
        "os_network": completed.stdout.strip(),
        "company_connect_denied_before_dns": True,
        "external_contacts": 0,
    }


class ModelAllowance:
    def __init__(
        self,
        directory: Path,
        gate: Path,
        run_id: str,
        model: str,
        *,
        gate_reader=require_live_gate,
        manifest_reader=source_manifest,
    ):
        self.directory, self.gate, self.run_id, self.model = directory, gate, run_id, model
        self.gate_reader, self.manifest_reader = gate_reader, manifest_reader
        self.counts = {lane: 0 for lane in LANES}
        self.started = time.monotonic()
        self.unknown = False
        self.lock = threading.Lock()
        self.validate()
        proof = self.gate_reader(gate, run_id, self.manifest_reader())
        carried = proof.native_probe.get("carried_allowances", {})
        self.limits = {
            lane: maximum - carried.get("counts", {}).get(lane, 0)
            for lane, maximum in LANES.items()
        }
        self.started -= carried.get("elapsed_seconds", 0)
        self.real_deadline = self.started + 90 * 60
        self.call_timeout = proof.native_probe["model_config"]["timeout_seconds"]
        assert proof.native_probe["model_config"]["model"] == model
        # This exact passing gate spends one original allowance once, across output paths.
        authorization_root = Path(proof.native_probe["authorization_root"])
        with (authorization_root / "allowance-opened.json").open("x") as marker:
            marker.write(
                json.dumps(
                    {
                        "run_id": run_id,
                        "ledger": str(directory.resolve()),
                        "physical_cap": sum(self.limits.values()),
                        "closed_allowance_reopen": False,
                    }
                )
            )
        self.path = directory / "model-contacts.jsonl"
        self.path.open("x").close()
        self.private = directory / "private-model-home"
        self.private.mkdir(mode=0o700)
        auth = Path.home() / ".codex/auth.json"
        self.original_auth_digest = hashlib.sha256(auth.read_bytes()).hexdigest()
        shutil.copyfile(auth, self.private / "auth.json")
        (self.private / "auth.json").chmod(0o600)
        auth_mode = json.loads(auth.read_bytes()).get("auth_mode")
        self.gateway = ModelGateway(
            self,
            upstream=(
                ("chatgpt.com", "/backend-api/codex")
                if auth_mode == "chatgpt"
                else ("api.openai.com", "/v1")
            ),
        )
        self._append(
            {
                "event": "authorization",
                "physical_cap": sum(self.limits.values()),
                "lane_caps": self.limits,
                "minutes": 90,
                "model": model,
                "previously_spent": sum(carried.get("counts", {}).values()),
                "historical_unknown_usage": carried.get("unknown_usage", []),
            }
        )

    def _append(self, event):
        with self.path.open("a") as stream:
            stream.write(
                json.dumps({"at": datetime.now(UTC).isoformat(), **event}, sort_keys=True) + "\n"
            )
            stream.flush()
            os.fsync(stream.fileno())

    def validate(self):
        if getattr(self, "closing", False):
            raise RuntimeError("The allowance is closing; no new contact permitted")
        proof = getattr(self, "gate_reader", require_live_gate)(
            self.gate, self.run_id, getattr(self, "manifest_reader", source_manifest)()
        )
        validate_carried(proof)
        for path, digest in getattr(self, "setup_manifest", {}).items():
            if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
                raise RuntimeError("Frozen live setup or admission configuration changed")
        if self.unknown:
            raise RuntimeError("Unknown usage stops further dispatch")
        if getattr(self, "blocked", False):
            raise RuntimeError("Denied egress stops further dispatch")
        if time.monotonic() - self.started >= 90 * 60:
            raise RuntimeError("Original ninety-minute elapsed allowance exhausted")

    def freeze_setup(self, *paths):
        self.setup_manifest = {
            str(path.resolve()): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths
        }
        self._append({"event": "setup_frozen", "manifest": self.setup_manifest})

    def reserve(self, lane, inference, raw):
        with self.lock:
            self.validate()
            if not getattr(self, "setup_manifest", None):
                raise RuntimeError("Freeze the actual live setup before provider contact")
            limits = getattr(self, "limits", LANES)
            if (
                lane not in limits
                or self.counts[lane] >= limits[lane]
                or sum(self.counts.values()) >= sum(limits.values())
            ):
                raise RuntimeError("Original physical-contact allowance exhausted")
            self.counts[lane] += 1
            number = sum(self.counts.values())
            contact = self.directory / f"contact-{number:03d}"
            contact.mkdir()
            (contact / "request.json").write_bytes(raw)
            self._append(
                {
                    "event": "reserved",
                    "number": number,
                    "lane": lane,
                    "inference": inference,
                    "request_sha256": hashlib.sha256(raw).hexdigest(),
                }
            )
            return contact

    def finish(self, contact, inference, raw, status, failure):
        with self.lock:
            (contact / "response.body").write_bytes(raw)
            usage = usage_from_body(raw)
            unknown = inference and usage is None
            self.unknown = self.unknown or unknown
            self._append(
                {
                    "event": "finished",
                    "number": int(contact.name.split("-")[1]),
                    "status": status,
                    "failure": failure,
                    "usage": usage,
                    "unknown_usage": unknown,
                }
            )

    def runner(self, lane):
        def run(command, prompt, workspace, timeout, environment=None, abort=None):
            from fyralis.providers.codex_transport import _run_process

            self.validate()
            args = list(command[:-1])
            for value in provider_options(self.gateway.url + "/" + lane + "/v1"):
                args.extend(["--config", value])
            args.append(command[-1])
            safe = {
                "PATH": os.environ["PATH"],
                "HOME": os.environ["HOME"],
                "CODEX_HOME": str(self.private),
                "LANG": "en_US.UTF-8",
                "HTTPS_PROXY": self.gateway.url,
                "HTTP_PROXY": self.gateway.url,
                "ALL_PROXY": self.gateway.url,
                "NO_PROXY": "127.0.0.1,localhost,::1",
                **(environment or {}),
            }
            # Neither a tool environment nor inherited configuration can override custody.
            safe["CODEX_HOME"] = str(self.private)
            wrapped = (
                "/usr/bin/sandbox-exec",
                "-p",
                NETWORK_POLICY,
                "/usr/bin/env",
                "-i",
                *(k + "=" + v for k, v in safe.items()),
                *args,
            )
            stage = self.directory / ("stage-" + str(time.monotonic_ns()))
            stage.mkdir()
            (stage / "prompt.txt").write_text(prompt)
            events = []
            try:
                return _run_process(
                    wrapped,
                    prompt,
                    workspace,
                    min(
                        timeout,
                        getattr(
                            self,
                            "real_deadline",
                            getattr(self, "started", time.monotonic()) + 90 * 60,
                        )
                        - time.monotonic(),
                    ),
                    diagnostic_sink=events.append,
                    abort=abort,
                )
            finally:
                response = Path(command[command.index("--output-last-message") + 1])
                if response.exists():
                    shutil.copyfile(response, stage / "response.json")
                (stage / "transport.json").write_text(json.dumps(events, indent=2))

        return run

    def close(self):
        self.gateway.close()
        shutil.rmtree(self.private)
        auth = Path.home() / ".codex/auth.json"
        self._append(
            {
                "event": "closed",
                "physical_contacts": sum(self.counts.values()),
                "counts": self.counts,
                "unknown_usage": self.unknown,
                "original_auth_matches": hashlib.sha256(auth.read_bytes()).hexdigest()
                == self.original_auth_digest,
                "denied_gateway_destinations": self.gateway.events,
            }
        )
